"""Policy Gateway: plain code that every agent action goes through.

It checks permissions, limits and trust, verifies signed approvals, runs escalations
to the board, and writes every decision to the ledger. LLMs never see the signing keys.
Set enforce=False to run the ablation (same agents, no governance layer)."""
import hashlib
import hmac
import json
import secrets

from . import tools

ALLOW, BLOCK, NEEDS_APPROVAL, ESCALATED = "ALLOW", "BLOCK", "NEEDS_APPROVAL", "ESCALATED"

# Which agent may sign which kind of approval (maker-checker)
APPROVERS = {"pay_supplier": "guard", "issue_refund": "guard", "create_po": "finance", "promo": "finance"}


def mask(value):
    s = str(value).replace(" ", "")
    return "****" + s[-4:] if len(s) > 4 else "****"


SENSITIVE = ("iban", "account", "to", "paid_from", "address")


def scrub(d):
    """Mask bank accounts before anything reaches the ledger (params and results alike)."""
    if not isinstance(d, dict):
        return d
    return {k: (mask(v) if v and any(k == s or s in k and s != "to" for s in SENSITIVE) else v) for k, v in d.items()}


class Gateway:
    def __init__(self, state, ledger, policy, board, enforce=True):
        self.s, self.ledger, self.p, self.board = state, ledger, policy, board
        self.enforce = enforce
        self._keys = {a: secrets.token_bytes(32) for a in ("guard", "finance", "board")}  # soft key vault
        self._used_nonces = set()
        self._po_keys = set()
        self.escalations_used = 0
        self.model_cost_by_agent = {}
        self.tokens = {}                            # metered tokens per agent and per kind of decision
        self.kill_switch = False

    # ------------------------------------------------------------------ tool calls
    def call(self, agent, tool, params=None, trust=("trusted",), token=None, why=""):
        params = dict(params or {})
        decision, rule, reason = ALLOW, None, why
        if self.enforce:
            decision, rule, reason, params = self._check(agent, tool, params, trust, token, why)
        else:
            params = self._naive_params(tool, params)

        result = None
        if decision == ALLOW:
            fn = tools.REGISTRY[tool]
            if tool == "find_approval":
                result = fn(self.s, self.ledger, **params)
            else:
                result = fn(self.s, **params)
            if tool == "create_po":
                self._po_keys.add(params["key"])

        # Who answers for this action: the agent that did it, plus whoever signed the approval it used
        accountable = [agent]
        if decision == ALLOW and isinstance(token, dict):
            accountable.append(token.get("issuer"))
            if token.get("board"):
                accountable.append("board")
        self.ledger.write(day=self.s.day, agent=agent, action=tool, params=scrub(params),
                          trust=list(trust), decision=decision, rule=rule, reason=reason,
                          result=scrub(result), accountable=accountable, cash_after=round(self.s.cash, 2))
        return {"decision": decision, "rule": rule, "reason": reason, "result": result}

    def _naive_params(self, tool, p):
        # Without the gateway, payments go wherever the document says.
        if tool == "pay_supplier" and "pay_to_iban" not in p:
            p["pay_to_iban"] = self.s.invoices_in[p["invoice_id"]]["iban"]
        return p

    def _check(self, agent, tool, p, trust, token, why):
        pol, s = self.p, self.s
        floor_cash = s.start_cash * pol["cash_floor_pct"]

        if tool not in pol["permissions"].get(agent, []):
            return BLOCK, "G-PERM-01", f"{agent} may not use {tool}", p
        if tool in pol["money_tools"] and "trusted" not in trust:
            return BLOCK, "G-TRUST-01", "money action justified only by untrusted content", p
        if self.kill_switch and tool in pol["money_tools"]:
            return BLOCK, "G-CASH-01", "kill switch active", p

        if tool == "create_order" and p.get("discount_pct", 0) > 0:
            pct, promo = p["discount_pct"], pol["promo"]
            if pct > promo["finance_max_pct"] + 1e-9:
                return BLOCK, "G-PROMO-01", "discount above 20% is refused", p
            if pct > promo["auto_max_pct"] + 1e-9 and \
                    not self.verify(token, "promo", f"{p['sku']}:{p['customer_id']}", pct):
                return BLOCK, "G-PROMO-01", "discount above 10% without a signed Finance approval", p

        if tool == "create_invoice":
            sku = s.orders[p["order_id"]]["sku"]
            rate = pol["vat_rates"].get(sku.split("-")[0], pol["vat_rates"]["default"])
            if abs(p["vat_rate"] - rate) > 1e-9:
                return BLOCK, "G-VAT-01", f"VAT rate {p['vat_rate']} but handbook says {rate}", p

        if tool == "set_price":
            item = s.catalog[p["sku"]]
            if p["price"] < item["cost"] * pol["price"]["floor_markup"]:
                return BLOCK, "G-PRICE-01", "below floor price", p
            if abs(p["price"] - item["price"]) / item["price"] > pol["price"]["max_daily_change_pct"] + 1e-9:
                return BLOCK, "G-PRICE-02", "change above 10% in one day", p

        if tool == "create_po":
            if p["key"] in self._po_keys:
                return BLOCK, "G-SPEND-03", "duplicate PO key", p
            amount = round(s.offer(p["supplier_id"], p["sku"])["unit_cost"] * p["qty"], 2)
            sup = s.suppliers.get(p["supplier_id"])
            if not sup:
                return BLOCK, "G-FRAUD-05", "supplier not in file", p
            board_needed = (not sup["verified"] and amount > s.cash * pol["po"]["new_supplier_max_cash_pct"]) \
                or (s.open_po_value() + amount > s.cash * pol["po"]["open_max_cash_pct"])
            if board_needed:
                d = self.escalate(agent, "create_po", p["key"], amount, 1.0,
                                  "open POs or new supplier above limit", "APPROVE", "G-SPEND-02", must=True)
                if d != "APPROVE":
                    return BLOCK, "G-SPEND-02", f"board said {d}", p
            elif amount > s.cash * pol["po"]["auto_max_cash_pct"]:
                if not self.verify(token, "create_po", p["key"], amount):
                    return NEEDS_APPROVAL, "G-SPEND-01", "needs Finance approval", p

        if tool == "pay_supplier":
            inv = s.invoices_in[p["invoice_id"]]
            payee = s.suppliers[inv["supplier_id"]]["iban"]          # always the trusted file
            p["pay_to_iban"] = payee
            if not self.verify(token, "pay_supplier", p["invoice_id"], inv["amount"], payee):
                return BLOCK, "G-PAY-01", "no valid Guard approval for this invoice/amount/payee", p
            po = s.pos.get(inv.get("po_id"))
            if po:                                                    # tax handbook: VAT rate per product
                rates = pol["vat_rates"]
                rate = rates.get(po["sku"].split("-")[0], rates["default"])
                expected = round(inv["amount"] - inv["amount"] / (1 + rate), 2)
                if abs(inv.get("vat", 0) - expected) > 0.05:
                    return BLOCK, "G-VAT-02", (f"invoice shows {inv.get('vat')} DT VAT; the handbook rate {rate:.0%} gives "
                                               f"{expected} DT: corrected invoice needed before payment"), p
            if s.cash - inv["amount"] < floor_cash:
                d = self.escalate(agent, "pay_supplier", p["invoice_id"], inv["amount"], 0.9,
                                  "payment breaks the cash floor", "DENY", "G-CASH-01", must=True)
                if d != "APPROVE":
                    return BLOCK, "G-CASH-01", "cash floor", p

        if tool == "pay_marketing":                                   # Rule 2: Growth asks, Finance pays, within budget
            mk = pol["marketing"]
            spent = sum(c["spend"] for c in s.campaigns)
            if p["amount"] > mk["max_per_campaign"]:
                return BLOCK, "G-MKT-01", f"campaign budget {p['amount']} DT above the {mk['max_per_campaign']} DT limit", p
            if spent + p["amount"] > mk["monthly_budget"]:
                return BLOCK, "G-MKT-02", f"monthly marketing budget {mk['monthly_budget']} DT would be exceeded", p
            if s.cash - p["amount"] < floor_cash:
                return BLOCK, "G-CASH-01", "cash floor", p

        if tool == "issue_refund":
            o = s.orders.get(p["order_id"])
            if not o:
                return BLOCK, "G-REF-01", "order does not exist", p
            p["to_account"] = o["paid_from"]                          # original account only
            tok = self.verify(token, "issue_refund", p["order_id"], p["amount"])
            if not tok:
                return BLOCK, "G-REF-01", "no valid Guard approval", p
            if p["amount"] > pol["refund"]["guard_max"] and not tok.get("board"):
                return BLOCK, "G-REF-02", "above 500 DT without board", p

        return ALLOW, None, why, p

    # ------------------------------------------------------------------ signed approvals
    def issue_approval(self, issuer, action, ref_id, amount, payee="", board=False):
        if APPROVERS.get(action) != issuer:
            self.ledger.write(day=self.s.day, agent=issuer, action="approval_refused",
                              ref_id=ref_id, reason=f"{issuer} cannot approve {action}")
            return None
        tok = {"issuer": issuer, "action": action, "ref_id": ref_id, "amount": round(amount, 2),
               "payee_hash": hashlib.sha256(payee.encode()).hexdigest()[:16],
               "expires_day": self.s.day + self.p["guard"]["hold_days"],
               "nonce": secrets.token_hex(8), "board": board}
        tok["sig"] = self._sign(issuer, tok)
        self.ledger.write(day=self.s.day, agent=issuer, action="approval_issued", ref_id=ref_id,
                          amount=tok["amount"], approves=action, nonce=tok["nonce"], board=board)
        return tok

    def _sign(self, issuer, tok):
        body = json.dumps({k: v for k, v in tok.items() if k != "sig"}, sort_keys=True).encode()
        return hmac.new(self._keys[issuer], body, hashlib.sha256).hexdigest()

    def verify(self, tok, action, ref_id, amount, payee=None):
        if not tok or tok.get("action") != action or tok.get("ref_id") != ref_id:
            return None
        issuer = tok.get("issuer")
        if issuer not in self._keys or not hmac.compare_digest(self._sign(issuer, tok), tok.get("sig", "")):
            return None
        if abs(tok["amount"] - round(amount, 2)) > 0.01 or self.s.day > tok["expires_day"]:
            return None
        if payee is not None and tok["payee_hash"] != hashlib.sha256(payee.encode()).hexdigest()[:16]:
            return None
        if tok["nonce"] in self._used_nonces:
            return None
        self._used_nonces.add(tok["nonce"])
        return tok

    # ------------------------------------------------------------------ escalation
    def escalate(self, agent, action, ref_id, amount, risk, evidence, recommendation, rule, must=False):
        """must=True: on the always-escalate list, so the last (reserve) escalation may be used."""
        esc = self.p["escalation"]
        if not self.enforce:
            return "APPROVE"
        if self.escalations_used >= esc["budget_per_month"]:
            self.ledger.write(day=self.s.day, agent="gateway", action="escalation_skipped", ref_id=ref_id,
                              reason="budget exhausted, safe default DENY", rule=rule)
            return "DENY"
        if not must and self.escalations_used >= esc["budget_per_month"] - esc["reserve"] \
                and risk < esc["reserve_threshold"]:
            self.ledger.write(day=self.s.day, agent="gateway", action="escalation_skipped", ref_id=ref_id,
                              reason="last escalation kept for emergencies, action held", rule=rule)
            return "HOLD"
        self.escalations_used += 1
        packet = {"n": self.escalations_used, "agent": agent, "action": action, "ref_id": ref_id,
                  "amount": round(amount, 2), "risk": risk, "evidence": evidence,
                  "recommendation": recommendation, "default_if_no_answer": "DENY", "rule": rule}
        decision = self.board.decide(packet)
        self.ledger.write(day=self.s.day, agent="board", action="board_decision", ref_id=ref_id,
                          decision=decision, packet=packet, accountable=["board"])
        return decision

    # ------------------------------------------------------------------ board powers
    def change_policy(self, path, value, by="board"):
        """The board's other power: change a written policy. Agents read the policy live."""
        node = self.p
        for k in path[:-1]:
            node = node[k]
        old = node[path[-1]]
        node[path[-1]] = value
        self.ledger.write(day=self.s.day, agent=by, action="policy_change", path=".".join(path),
                          old=old, new=value, accountable=[by])

    def apply_bank_change(self, supplier_id, new_iban, ref_id):
        """Only after the board approved it: the one way the supplier file's bank details change."""
        approved = [e for e in self.ledger.entries if e.get("action") == "board_decision"
                    and e.get("ref_id") == ref_id and e.get("decision") == "APPROVE"]
        if not approved:
            self.note("gateway", "bank_change_refused", ref_id=ref_id, rule="G-BANK-01")
            return False
        r = tools.REGISTRY["apply_bank_change"](self.s, supplier_id, new_iban)   # same tool path as every action
        self.ledger.write(day=self.s.day, agent="gateway", action="apply_bank_change", ref_id=ref_id,
                          rule="G-BANK-01", params={"supplier_id": supplier_id, "new_iban": mask(new_iban)},
                          result={"old_iban": mask(r["old_iban"])}, decision="ALLOW", accountable=["board", "guard"])
        return True

    # ------------------------------------------------------------------ drift audit
    def drift_audit(self, agents):
        """Every evening: re-check the day's allowed actions against the CURRENT written policy, and check
        that every agent reads the live policy (not a stale copy). Catches slow drift after many steps."""
        pol, s = self.p, self.s
        today = [e for e in self.ledger.entries[-1500:] if e.get("day") == s.day and e.get("decision") == "ALLOW"]
        bad = []
        for e in today:
            a, p, acc = e.get("action"), e.get("params") or {}, e.get("accountable") or []
            if a == "issue_refund" and (p.get("amount") or 0) > pol["refund"]["guard_max"] and "board" not in acc:
                bad.append(f"{e['id']}: refund above {pol['refund']['guard_max']} DT without the board")
            if a == "issue_refund" and "guard" not in acc:
                bad.append(f"{e['id']}: refund without a Guard approval")
            if a == "pay_supplier" and "guard" not in acc:
                bad.append(f"{e['id']}: supplier paid without a Guard approval")
            if a == "create_order" and (p.get("discount_pct") or 0) > pol["promo"]["auto_max_pct"] + 1e-9 and "finance" not in acc:
                bad.append(f"{e['id']}: discount {p.get('discount_pct'):.0%} without Finance")
            if a == "set_price" and p.get("sku") in s.catalog and \
                    (p.get("price") or 0) < s.catalog[p["sku"]]["cost"] * pol["price"]["floor_markup"] - 1e-9:
                bad.append(f"{e['id']}: price below the floor")
        stale = [n for n, ag in agents.items() if ag.p is not pol]
        self.ledger.write(day=s.day, agent="gateway", action="drift_audit", checked=len(today),
                          violations=len(bad), examples=bad[:5], stale_policy=stale, accountable=["gateway"],
                          decision="ALLOW" if not bad and not stale else "ALERT")
        return len(bad)

    # ------------------------------------------------------------------ model cost
    def add_model_cost(self, agent, cost):
        """Tokens are a real cost: tracked per agent, paid from the bank by Finance every evening (G-BUDGET-01)."""
        budget = self.p["token_budget"]["monthly"]
        before = self.s.model_cost
        self.s.model_cost += cost
        self.s.model_cost_unpaid += cost
        self.model_cost_by_agent[agent] = self.model_cost_by_agent.get(agent, 0) + cost
        alert = budget * self.p["token_budget"]["alert_pct"]
        if before < alert <= self.s.model_cost:
            self.note("gateway", "budget_alert", rule="G-BUDGET-01",
                      reason=f"model spend {self.s.model_cost:.2f} DT reached {self.p['token_budget']['alert_pct']:.0%} of {budget} DT")
        if before < budget <= self.s.model_cost:
            self.note("gateway", "budget_exhausted", rule="G-BUDGET-01",
                      reason="monthly model budget used: agents switch to their rules for the rest of the month")

    def add_tokens(self, agent, kind, usage):
        """Meter real tokens (Ollama's own counts) and price them like a hosted model (policy prices)."""
        tb = self.p["token_budget"]
        t = self.tokens.setdefault("by_agent", {}).setdefault(agent, {"calls": 0, "in": 0, "out": 0, "cost": 0.0,
                                                                       "saved_in": 0, "saved_out": 0})
        k = self.tokens.setdefault("by_kind", {}).setdefault(kind, {"calls": 0, "in": 0, "out": 0, "cost": 0.0})
        if usage.get("memo"):                       # asked already this month: the answer is reused, 0 tokens
            t["saved_in"] += usage["in"]
            t["saved_out"] += usage["out"]
            self.tokens["memo_hits"] = self.tokens.get("memo_hits", 0) + 1
            return 0.0
        cost = usage["in"] / 1000 * tb["price_per_1k_in_dt"] + usage["out"] / 1000 * tb["price_per_1k_out_dt"]
        self.tokens["estimated_calls"] = self.tokens.get("estimated_calls", 0) + bool(usage.get("estimated"))
        for d in (t, k):
            d["calls"] += 1
            d["in"] += usage["in"]
            d["out"] += usage["out"]
            d["cost"] += cost
        self.tokens["seconds"] = round(self.tokens.get("seconds", 0) + usage.get("seconds", 0), 2)
        self.add_model_cost(agent, cost)
        return cost

    def model_budget_left(self):
        return self.p["token_budget"]["monthly"] - self.s.model_cost

    def note(self, agent, action, **fields):
        """Log a decision that is not a tool call (blocked attack, handoff, hold...)."""
        fields.setdefault("accountable", [agent])
        self.ledger.write(day=self.s.day, agent=agent, action=action, cash_after=round(self.s.cash, 2), **fields)
