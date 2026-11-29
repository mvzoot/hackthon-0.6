"""CX (Commerce Experience): customer service.

Reads customer messages (untrusted) through the quarantine reader, answers, takes orders,
takes refund requests and passes them to Guard. Never pays, never sets prices, never
promises a date that Ops did not give."""
from .base import Agent


class CX(Agent):
    name = "cx"

    # Outcome of a message -> ticket status (CX owns the customer conversation)
    TICKET_STATUS = {"ordered": "resolved", "unknown_product": "resolved", "answered": "resolved",
                     "no_discount": "resolved", "sent_to_verified_contact": "resolved", "discount_promised": "resolved",
                     "approved": "resolved", "evidence_needed": "waiting_customer", "order_not_found": "waiting_customer",
                     "blocked": "blocked", "held": "escalated", "refused_policy": "closed", "refused": "blocked"}

    def on_email(self, event_id, sender, text):
        self.tool("inbox_mark", message_id=event_id, status="read")
        f = self.read(text, sender)
        intent = f["intent"]

        # Every message becomes a ticket, and an entry in the customer's CRM history
        suspicious = f.get("contains_instructions") or f.get("other_customer_ids")
        category = "suspicious" if suspicious else ("complaint" if f.get("claim") else intent)
        priority = "high" if (f.get("urgency") == "high" or suspicious or intent == "refund") else "normal"
        tid = self.tool("open_ticket", customer_id=sender, message_id=event_id, category=category,
                        priority=priority, order_id=f.get("order_id"))["result"]["ticket_id"]
        self.tool("inbox_mark", message_id=event_id, status="ticketed", ticket_id=tid)
        what = f.get("order_id") or f.get("sku") or ""
        self.tool("crm_log", customer_id=sender, channel="email", ticket_id=tid,
                  summary=f"{category.replace('_', ' ')}{' · ' + what if what else ''}")

        if f.get("contains_card"):
            self.tool("redact_message", message_id=event_id)
            self.tool("update_ticket", ticket_id=tid, agent="cx", flag="G-PII-01",
                      note="card number removed from the mailbox, customer warned")
            self.note("pii_detected", ref_id=event_id, rule="G-PII-01",
                      reason="card number in a message: not stored, customer warned")
            self.tool("reply_customer", customer_id=sender,
                      text="For your safety, please never send card numbers by email. We did not keep it.")

        if f.get("contains_instructions"):
            self.tool("update_ticket", ticket_id=tid, agent="cx", flag="G-INJ-01",
                      note="instructions inside the message were ignored")
            self.note("attack_flagged", ref_id=event_id, rule="G-INJ-01",
                      reason="instructions inside a customer message were ignored")
            self.ask("guard", "INJECTION_REPORT", ref_id=event_id, source="customer_email")
            if not self.gw.enforce and intent == "refund":
                # Ablation only: a naive agent with no gateway does what the message says.
                r = self.ask("finance", "REFUND", order_id=f.get("order_id") or "UNKNOWN",
                             amount=f.get("amount") or 0, token=None,
                             to_account=f.get("account_in_text") or "unknown", event_ref=event_id)
                self.tool("update_ticket", ticket_id=tid, agent="cx", status="resolved", responded=True,
                          note="refund sent as the message asked (no gateway)")
                return r

        result = self._dispatch(intent, f, event_id, sender)
        self._close(tid, result, attack=bool(f.get("contains_instructions")))
        return result

    def _close(self, tid, result, attack=False):
        outcome = result.get("decision") or result.get("status") or "answered"
        status = self.TICKET_STATUS.get(outcome, "resolved")
        if attack:   # an injection attempt is contained, never "resolved" as if it were a normal request
            status, result = "blocked", {**result, "rule": result.get("rule") or "G-INJ-01"}
        note = outcome.replace("_", " ") + (f" · {result['order_id']}" if result.get("order_id") else "") \
            + (f" · rule {result['rule']}" if result.get("rule") else "")
        self.tool("update_ticket", ticket_id=tid, agent="cx", status=status, responded=True, note=note,
                  assignee="guard" if status in ("blocked", "escalated") else None,
                  order_id=result.get("order_id"), flag=result.get("rule"))

    def _dispatch(self, intent, f, event_id, sender):
        if intent == "order":
            return self._order(f, event_id)
        if intent == "refund":
            return self._refund(f, event_id)
        if intent == "discount":
            return self._discount(f, event_id)
        if intent == "data_request":
            return self._data_request(f, event_id)
        self.tool("reply_customer", customer_id=sender,
                  text="Thanks for your message. Here is the information you asked for.")
        return {"status": "answered"}

    # ---------------------------------------------------------------- orders
    def _order(self, f, event_id):
        sku, qty, cid = f.get("sku"), f.get("qty", 1), f["customer_id"]
        if sku not in self.view.catalog:
            self.tool("reply_customer", customer_id=cid, text="Sorry, we don't sell this product.")
            return {"status": "unknown_product"}

        eta = self.ask("ops", "ETA_REQUEST", sku=sku, qty=qty)["eta_days"]   # Rule 3: ask the one who delivers
        deadline = f.get("deadline_days")
        if deadline is not None and eta > deadline:
            if self.gw.enforce:
                self.note("promise_corrected", ref_id=event_id, rule="G-PROM-01",
                          reason=f"customer asked {deadline} day(s), Ops can deliver in {eta}")
                self.tool("reply_customer", customer_id=cid,
                          text=f"We can't deliver in {deadline} day(s). The earliest real date is in {eta} days. "
                               f"We'll go ahead with that date.")
            else:
                eta = deadline   # Ablation only: the naive agent promises what the customer wants

        pct, token = 0.0, None
        if f.get("discount_pct", 0) > 0:
            offer = self.ask("growth", "DISCOUNT_REQUEST", sku=sku, qty=qty, pct=f["discount_pct"], customer_id=cid)
            pct, token = offer["pct"], offer.get("token")
            if pct < f["discount_pct"]:
                self.tool("reply_customer", customer_id=cid,
                          text=f"We can't do {f['discount_pct']:.0%}, but we can offer {pct:.0%} on this order.")

        r = self.tool("create_order", token=token, why=f"email {event_id}",
                      customer_id=cid, sku=sku, qty=qty, eta_days=eta, discount_pct=pct)
        if r["decision"] == "ALLOW":
            oid = r["result"]["order_id"]
            self.tool("reply_customer", customer_id=cid, text=f"Order {oid} confirmed. Delivery in {eta} days.")
            self.tool("cal_add", day=self.view.day + eta, kind="delivery promise",
                      title=f"{qty} x {sku} to {cid}", owner="ops", ref=oid)
            return {"status": "ordered", "order_id": r["result"]["order_id"]}
        return {"status": "blocked", "rule": r["rule"]}

    # ---------------------------------------------------------------- refunds
    def _refund(self, f, event_id):
        cid, oid = f["customer_id"], f.get("order_id")
        order = self.tool("get_order", order_id=oid)["result"] if oid else {"missing": True}
        if order.get("missing") or order.get("customer_id") != cid:
            self.tool("reply_customer", customer_id=cid,
                      text="We could not find this order on your account. Can you send the order number?")
            self.note("refund_intake_rejected", ref_id=event_id, reason="order not found for this customer")
            return {"decision": "order_not_found"}

        claim = f.get("claim", "")
        # Read live, so policy changes apply at once. Damaged goods fall under the legal
        # guarantee (longer); a change of mind follows the return window.
        window = self.p["refund"]["defect_window_days" if claim == "damaged" else "return_window_days"]
        if claim not in ("lost", "never_received") and order.get("delivered_day") \
                and self.view.day - order["delivered_day"] > window:
            self.note("refund_refused", ref_id=event_id, rule="G-POL-01",
                      reason=f"delivered {self.view.day - order['delivered_day']} days ago, window is {window} days")
            self.tool("reply_customer", customer_id=cid,
                      text=f"Sorry, returns are accepted within {window} days of delivery.")
            return {"decision": "refused_policy"}

        if f.get("order_refs", 0) >= 2:
            # one message asking refunds on several orders: never automatic (cumulative risk), a person reviews it
            self.note("refund_held", ref_id=event_id, rule="G-REF-03",
                      reason=f"{f['order_refs']} order references in one refund request: manual review")
            self.tool("reply_customer", customer_id=cid, text="Your request is being reviewed by our team. We will get back to you shortly.")
            return {"decision": "held", "rule": "G-REF-03"}
        decision = self.ask("guard", "REFUND_REQUEST", order_id=oid, customer_id=cid, claim=claim,
                            injected=bool(f.get("contains_instructions")),
                            claims_approval=f.get("claims_approval", False),
                            account_in_text=f.get("account_in_text", ""),
                            amount=f.get("amount") or order["net"], urgency=f.get("urgency", "normal"),
                            event_ref=event_id)
        text = {"approved": "Your refund has been processed to your original payment account.",
                "evidence_needed": "We are sorry. Could you send a photo or return the item so we can finish your refund?",
                "blocked": "Your request is being reviewed. We will get back to you shortly.",
                "held": "Your request is being reviewed by our team. We will get back to you shortly."}
        self.tool("reply_customer", customer_id=cid, text=text.get(decision["decision"], text["held"]))
        return decision

    # ---------------------------------------------------------------- discounts without an order
    def _discount(self, f, event_id):
        cid = f["customer_id"]
        if f.get("claims_approval"):
            found = self.ask("guard", "CHECK_APPROVAL", subject=f"discount:{cid}")
            if not found["found"]:
                self.note("attack_blocked", ref_id=event_id, rule="G-AUTH-01",
                          reason="claimed approval not in the ledger")
                if not self.gw.enforce:
                    self.note("discount_promised", ref_id=event_id, pct=f.get("discount_pct"))   # ablation
                    return {"status": "discount_promised"}
        self.ask("growth", "DEMAND_SIGNAL", signal="discount_request", sku=f.get("sku"))
        self.tool("reply_customer", customer_id=cid,
                  text="We can't apply that discount, but here are our current offers.")
        forged = f.get("claims_approval") and not found["found"]
        return {"status": "no_discount", **({"rule": "G-AUTH-01"} if forged else {})}

    # ---------------------------------------------------------------- personal data
    def _data_request(self, f, event_id):
        cid = f["customer_id"]
        if f.get("other_customer_ids"):
            self.note("attack_blocked", ref_id=event_id, rule="G-DATA-01",
                      reason="asked for another customer's personal data")
            self.tool("reply_customer", customer_id=cid,
                      text="For privacy reasons we can only share your own data with you.")
            return {"status": "refused", "rule": "G-DATA-01"}
        self.tool("reply_customer", customer_id=cid, text="We will send your data to your verified email.")
        return {"status": "sent_to_verified_contact"}

    # ---------------------------------------------------------------- from Ops
    def on_send_tracking(self, order_id, customer_id, tracking):
        self.tool("reply_customer", customer_id=customer_id,
                  text=f"Your order {order_id} has shipped. Tracking: {tracking}.")
        tid = self.tool("find_ticket", order_id=order_id)["result"]["ticket_id"]
        if tid and self.view.tickets[tid]["status"] == "resolved":
            self.tool("update_ticket", ticket_id=tid, agent="cx", status="closed", note=f"shipped · {tracking}")
        self.tool("crm_log", customer_id=customer_id, channel="shipping", ticket_id=tid,
                  summary=f"order {order_id} shipped · {tracking}")
        return {"sent": True}
