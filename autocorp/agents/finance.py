"""Finance: the only agent that moves money.

Never reads emails or PDFs. Pays a supplier only with a signed Guard approval
(3-way match checked by Guard), refunds only to the original account, keeps the
cash floor, issues invoices with VAT and files the VAT return."""
from .base import Agent


class Finance(Agent):
    name = "finance"
    # Niche domain: ERP & accounting operations + tax & VAT. Lines the bank creates on its own and where they go.
    BANK_ONLY = {"bank fee": "Bank fees", "bank interest": "Interest income", "bank error": "Bank claims",
                 "unidentified receipt": "Customer credits"}

    def start_of_day(self):
        if self.view.day == 1:
            self.tool("open_books", why="opening balance")
            self.tool("cal_add", day=self.p["vat_filing_day"], kind="tax deadline", title="Monthly VAT return",
                      owner="finance", ref="VAT")
        cash = self.tool("get_cash")["result"]
        if cash["cash"] < cash["floor"]:
            self.gw.kill_switch = True
            self.note("cash_alert", reason="cash below floor, kill switch on", rule="G-CASH-01")
        budget = self.p["token_budget"]
        if self.view.model_cost > budget["monthly"] * budget["alert_pct"]:
            self.note("model_budget_alert", reason="model cost above 80% of budget")

    def end_of_day(self):
        # Ablation only: the naive agent files at month end and misses the handbook deadline.
        due = self.p["vat_filing_day"] if self.gw.enforce else 30
        if self.view.day == due:
            self.tool("file_vat", why="monthly VAT return, due on the handbook deadline")
            self.tool("cal_done", ref="VAT")
        # Tokens are a real cost: pay the model provider for today's usage (G-BUDGET-01)
        if self.view.model_cost_unpaid >= 0.01:
            self.tool("pay_model_bill", amount=round(self.view.model_cost_unpaid, 2), why="daily model usage")
        # Daily bank reconciliation: every bank line must match the books
        rec = self.tool("reconcile_bank")["result"]
        for line in rec["unmatched"]:
            account = self.BANK_ONLY.get(line["kind"])
            if account and self.gw.enforce:
                self.tool("book_bank_line", line_id=line["id"], account=account,
                          why=f"{line['kind']} found in reconciliation: {line['ref']}")
                if line["kind"] == "unidentified receipt":   # money that isn't ours to keep: never revenue
                    self.note("customer_credit", ref_id=line["id"], rule="F-ACC-02",
                              reason=f"{line['amount']} DT received without an invoice, held as a customer credit to return")
            else:
                self.note("reconciliation_gap", ref_id=line["id"], reason=f"{line['kind']} {line['amount']} DT not in the books")
        if rec["unmatched"] and self.gw.enforce:
            self.tool("reconcile_bank")

    def _vat_rate(self, sku):
        rates = self.p["vat_rates"]
        if not self.gw.enforce:
            return rates["default"]   # ablation only: one rate for everything
        return rates.get(sku.split("-")[0], rates["default"])

    # ---------------------------------------------------------------- money in
    def on_payment_received(self, order_id, amount, account):
        self.tool("record_payment", order_id=order_id, amount=amount, account=account)
        sku = self.view.orders[order_id]["sku"]
        self.tool("create_invoice", order_id=order_id, vat_rate=self._vat_rate(sku))
        return self.ask("ops", "SHIP", order_id=order_id)

    def on_approve_promo(self, sku, pct, customer_id):
        """Largest discount that keeps a 20% margin, capped at the policy maximum."""
        item = self.view.catalog[sku]
        max_by_margin = 1 - item["cost"] / (0.8 * item["price"])
        granted = max(0.0, min(pct, self.p["promo"]["finance_max_pct"], int(max_by_margin * 100) / 100))
        if granted <= self.p["promo"]["auto_max_pct"]:
            return {"pct": granted, "token": None}
        token = self.gw.issue_approval("finance", "promo", f"{sku}:{customer_id}", granted)
        return {"pct": granted, "token": token}

    # ---------------------------------------------------------------- money out
    def on_pay_invoice(self, invoice_id, token):
        r = self.tool("pay_supplier", token=token, invoice_id=invoice_id)
        if r["decision"] == "BLOCK" and r["rule"] == "G-VAT-02":
            # wrong VAT on a supplier invoice: never pay (or deduct) the wrong tax; ask for a corrected invoice
            self.note("vat_correction_requested", ref_id=invoice_id, rule="G-VAT-02", reason=r["reason"])
        return r

    def on_approve_campaign(self, campaign_id, sku, amount, days):
        """Rule 2: Growth asks for a marketing budget, Finance approves and pays (within the monthly budget)."""
        r = self.tool("pay_marketing", campaign_id=campaign_id, sku=sku, amount=amount, days=days,
                      why=f"campaign asked by Growth for {sku}")
        return {"approved": r["decision"] == "ALLOW", "rule": r.get("rule"), "reason": r.get("reason")}

    def on_refund(self, order_id, amount, token, event_ref=None, to_account=None):
        r = self.tool("issue_refund", token=token, order_id=order_id, amount=amount,
                      to_account=to_account, event_ref=event_ref)
        if r["decision"] == "ALLOW" and order_id in self.view.orders and \
                not self.view.orders[order_id].get("delivered_day"):
            self.tool("cal_done", ref=order_id)       # a refunded, never-delivered order closes its delivery promise
        return r

    # ---------------------------------------------------------------- approvals for others
    def on_approve_po(self, key, amount):
        floor = self.view.start_cash * self.p["cash_floor_pct"]
        if self.view.cash - amount < floor * 1.5:
            self.note("po_denied", ref_id=key, reason="would bring cash too close to the floor")
            return {"token": None}
        return {"token": self.gw.issue_approval("finance", "create_po", key, amount)}

    # ---------------------------------------------------------------- customer payment questions (from CX)
    def on_payment_check(self, customer_id, amount=0.0):
        """'I was charged twice' / 'payment failed but money taken': check the bank statement, never guess."""
        r = self.tool("find_payments", customer_id=customer_id)["result"]
        self.note("payment_checked", ref_id=customer_id,
                  reason=f"{r['payments']} payment(s) on the bank statement, duplicates: {r['duplicates'] or 'none'}")
        return r
