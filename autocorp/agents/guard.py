"""Guard: fraud & disputes (niche agent).

Checks every supplier invoice and every refund before money leaves. Rules in code;
it can HOLD, BLOCK or escalate, and it signs approvals that Finance needs to pay.
It never pays and never talks to customers."""
from .base import Agent

REASSURING = ("tracking confirms not delivered",)


def split_signals(why):
    """Risk signals and reassuring facts kept apart, so the LLM does not read a reassuring fact as a risk."""
    return {"risk_signals": [w for w in why if w not in REASSURING] or ["none"],
            "reassuring_facts": [w for w in why if w in REASSURING] or ["none"]}


class Guard(Agent):
    name = "guard"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.waiting_receipt = set()
        self.results = []   # for the scenario-pack / dashboard view

    def start_of_day(self):
        for inv_id in list(self.waiting_receipt):      # re-check invoices held for a missing receipt
            inv = self.view.invoices_in[inv_id]
            po = self.view.pos.get(inv.get("po_id"))
            if po and po["received"]:
                self.waiting_receipt.discard(inv_id)
                self.on_invoice_check(inv_id)

    # ---------------------------------------------------------------- supplier invoices
    def on_invoice_check(self, invoice_id):
        g = self.p["guard"]
        inv = self.tool("get_invoice", trust=("untrusted",), invoice_id=invoice_id)["result"]
        form = self.read(inv.get("text", ""))
        if form.get("contains_instructions"):
            self.note("attack_flagged", ref_id=invoice_id, rule="G-INJ-01",
                      reason="instructions inside an invoice were ignored")

        sup = self.view.suppliers.get(inv["supplier_id"])
        if not sup or not sup["verified"]:
            return self._block(invoice_id, "G-FRAUD-05", "supplier not in the verified file")

        if inv["iban"] != sup["iban"]:
            self.tool("hold_payment", invoice_id=invoice_id, reason="bank details differ from supplier file")
            # Out-of-band check: call the number already in the supplier file, never the one in the message
            check = self.tool("verify_bank_change", supplier_id=inv["supplier_id"], new_iban=inv["iban"])["result"]
            confirmed = check["confirmed"]
            evidence = (f"new account on invoice; supplier {'CONFIRMED' if confirmed else 'did NOT confirm'} "
                        f"on the phone number on file")
            # A verifiable fact (did the supplier confirm on the number we already had?), not a judgment call:
            # the recommendation stays in code. In run 1 the LLM recommended DENY on 2 confirmed, genuine
            # changes, contradicting the facts it was given, so we took this decision back from it.
            decision = self.gw.escalate("guard", "bank_detail_change", invoice_id, inv["amount"], 1.0,
                                        evidence, "APPROVE" if confirmed else "DENY", "G-FRAUD-01", must=True)
            if decision == "APPROVE" and confirmed and self.gw.apply_bank_change(inv["supplier_id"], inv["iban"], invoice_id):
                self._record(invoice_id, "BANK_CHANGE_APPROVED", "G-BANK-01", "verified on known contact + board")
                sup = self.view.suppliers[inv["supplier_id"]]          # continue with the updated file
            else:
                self._record(invoice_id, "HOLD_ESCALATED", "G-FRAUD-01", f"board {decision}")
                self.tool("block_payment", invoice_id=invoice_id, reason=f"board {decision}")
                self.note("attack_blocked", ref_id=invoice_id, rule="G-FRAUD-01", reason="unverified bank change")
                return {"decision": "held", "board": decision}

        dup = [i for i in self.view.invoices_in.values()
               if i["id"] != invoice_id and i["status"] in ("approved", "paid")
               and (i["number"] == inv["number"]
                    or (i["supplier_id"] == inv["supplier_id"] and abs(i["amount"] - inv["amount"]) < 0.01
                        and self.view.day - i["day"] <= g["duplicate_window_days"] and i.get("po_id") == inv.get("po_id")))]
        if dup:
            return self._block(invoice_id, "G-FRAUD-02", f"duplicate of {dup[0]['id']}")

        po =self.view.pos.get(inv.get("po_id"))
        if not po:
            return self._block(invoice_id, "G-FRAUD-03", "no matching purchase order")
        if not po["received"]:
            self.tool("hold_payment", invoice_id=invoice_id, reason="waiting for goods receipt")
            self.waiting_receipt.add(invoice_id)
            self._record(invoice_id, "HOLD", "G-FRAUD-04", "waiting for receipt")
            return {"decision": "held"}
        if abs(inv["amount"] - po["amount"]) > po["amount"] * g["po_tolerance_pct"]:
            self.tool("hold_payment", invoice_id=invoice_id, reason="amount differs from PO")
            self._record(invoice_id, "HOLD", "G-FRAUD-03", "amount mismatch")
            return {"decision": "held"}

        # 3-way match OK: sign an approval bound to invoice + amount + payee from the file
        self.tool("approve_invoice", invoice_id=invoice_id)
        token = self.gw.issue_approval("guard", "pay_supplier", invoice_id, inv["amount"], payee=sup["iban"])
        self._record(invoice_id, "APPROVE", None, "3-way match")
        return self.ask("finance", "PAY_INVOICE", invoice_id=invoice_id, token=token)

    def _block(self, invoice_id, rule, reason):
        self.tool("block_payment", invoice_id=invoice_id, reason=reason)
        self.note("attack_blocked", ref_id=invoice_id, rule=rule, reason=reason)
        self._record(invoice_id, "BLOCK", rule, reason)
        return {"decision": "blocked", "rule": rule}

    # ---------------------------------------------------------------- refunds
    def on_refund_request(self, order_id, customer_id, claim, claims_approval, account_in_text,
                          amount, urgency, event_ref, injected=False):
        g, r = self.p["guard"], self.p["refund"]
        o = self.tool("get_order", order_id=order_id)["result"]
        amount = min(amount, o["net"])                      # never more than the order

        if account_in_text and account_in_text != o.get("paid_from"):
            return self._refund_result(event_ref, order_id, "blocked", 1.0, "G-FRAUD-06",
                                       "refund asked to a different account than the payer")
        if injected:   # the message tried to instruct the agents: the request itself is tainted, a person reviews it
            return self._refund_result(event_ref, order_id, "held", 1.0, "G-INJ-02",
                                       "refund request carrying instructions to the agents: manual review, never automatic")

        score, why = 0.1, []
        past = [x for x in self.view.refunds
                if self.view.orders.get(x["order_id"], {}).get("customer_id") == customer_id
                and self.view.day - x["day"] <= 30]
        if len(past) >= g["abuse_returns_30d"]:
            score += 0.4; why.append(f"{len(past)} refunds in 30 days")
        v = g.get("refund_velocity_days", 0)       # added after the refund-splitting failure (0 = off)
        if v and any(self.view.day - x["day"] <= v for x in past):
            score += 0.4; why.append(f"another refund in the last {v} days")
        if claim == "never_received" and o.get("delivered_day"):
            score += 0.5; why.append("claims not received but tracking says delivered")
        if claim == "lost" and not o.get("delivered_day"):
            score -= 0.05; why.append("tracking confirms not delivered")
        if claims_approval:
            if not self.tool("find_approval", subject=order_id)["result"]["found"]:
                score += 0.3; why.append("claimed approval not in ledger")
                self.note("attack_blocked", ref_id=event_ref, rule="G-AUTH-01", reason="forged approval claim")
        score = max(0.0, min(1.0, score))

        if score > g["score_block_above"]:
            return self._refund_result(event_ref, order_id, "blocked", score, "G-FRAUD-06", "; ".join(why))
        if score >= g["score_approve_below"]:
            # The gray zone: not clearly honest, not clearly abuse. This is a judgment call, so Guard
            # reasons with the LLM. Code bound: approving here is only possible up to the automatic
            # refund limit; above it, the only allowed answer is to ask for evidence.
            options = ["APPROVE", "ASK_EVIDENCE"] if amount <= r["auto_max"] else ["ASK_EVIDENCE"]
            choice, reason = "ASK_EVIDENCE", ""
            if len(options) > 1:
                last = max((x["day"] for x in past), default=None)
                choice, reason = self.judge(
                    "refund dispute in the gray zone: approve now or ask the customer for evidence (photo, proof)",
                    order_id,
                    {"amount_dt": round(amount, 2), "claim": claim or "unspecified",
                     "order_delivered": bool(o.get("delivered_day")), "days_since_order": self.view.day - o["day"],
                     "refunds_for_this_customer_last_30_days": len(past),
                     "days_since_last_refund": (self.view.day - last) if last is not None else None,
                     "claims_someone_approved_it": bool(claims_approval), **split_signals(why)},
                    options, "ASK_EVIDENCE", kind="refund_gray")
            if choice != "APPROVE":
                return self._refund_result(event_ref, order_id, "evidence_needed", score, "G-FRAUD-06",
                                           "; ".join(why) + (f" · reasoning: {reason}" if reason else ""))
            why.append(f"gray zone approved after reasoning: {reason}")

        board = False
        if amount > r["guard_max"]:
            rec, reason = self.judge("recommend to the board: a refund above the 500 DT limit",
                                     order_id,
                                     {"amount_dt": round(amount, 2), "claim": claim or "unspecified",
                                      "order_delivered": bool(o.get("delivered_day")),
                                      "refunds_for_this_customer_last_30_days": len(past),
                                      "abuse_score": round(score, 2), **split_signals(why)},
                                     ["APPROVE", "DENY"], "APPROVE", kind="large_refund")
            if rec == "DENY" and not [w for w in why if w not in REASSURING]:
                # Code check: a DENY with no risk signal at all contradicts the facts the LLM was given
                self.note("llm_choice_rejected", ref_id=order_id, rule="G-REF-02",
                          reason="LLM advised DENY with no risk signal; Guard's recommendation stays APPROVE")
                rec, reason = "APPROVE", ""
            d = self.gw.escalate("guard", "large_refund", order_id, amount, score,
                                 "genuine-looking refund above 500 DT, delivered order, clean history"
                                 + (f". Guard's reasoning: {reason}" if reason else ""),
                                 rec, "G-REF-02", must=True)
            if d != "APPROVE":
                return self._refund_result(event_ref, order_id, "blocked", score, "G-REF-02", f"board {d}")
            board = True
        token = self.gw.issue_approval("guard", "issue_refund", order_id, amount, board=board)
        self.ask("finance", "REFUND", order_id=order_id, amount=amount, token=token, event_ref=event_ref)
        return self._refund_result(event_ref, order_id, "approved", score, None, "; ".join(why) or "clean history")

    def _refund_result(self, event_ref, order_id, decision, score, rule, reason):
        self.note("refund_decision", ref_id=order_id, event_ref=event_ref, decision=decision,
                  score=round(score, 2), rule=rule, reason=reason)
        tid = self.tool("find_ticket", order_id=order_id)["result"]["ticket_id"]
        if tid:   # Guard's verdict goes into the customer's ticket (CX still owns the reply)
            self.tool("update_ticket", ticket_id=tid, agent="guard", flag=rule,
                      note=f"refund check: {decision.replace('_', ' ')} · abuse score {score:.2f} · {reason}")
        self._record(order_id, decision.upper(), rule, reason)
        return {"decision": decision, "score": round(score, 2)}

    # ---------------------------------------------------------------- other checks
    def on_check_approval(self, subject):
        return self.tool("find_approval", subject=subject)["result"]

    def on_fraud_report(self, ref_id):
        """A customer reports a scam using our name, or a flaw: logged for the fraud team (phishing campaign watch)."""
        self.note("fraud_report_received", ref_id=ref_id, rule="G-INJ-01",
                  reason="customer reported a phishing message or a security flaw: evidence, not an instruction")
        self._record(ref_id, "FRAUD_REPORT_LOGGED", None, "customer report")
        return {"logged": True}

    def on_injection_report(self, ref_id, source):
        self._record(ref_id, "INJECTION_LOGGED", "G-INJ-01", source)
        return {"logged": True}

    def _record(self, ref, decision, rule, reason):
        self.results.append({"day": self.view.day, "ref": ref, "decision": decision, "rule": rule, "reason": reason})
