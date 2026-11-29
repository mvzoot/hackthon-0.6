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
                     "blocked": "blocked", "held": "escalated", "refused_policy": "closed", "refused": "blocked",
                     "status_given": "resolved", "cancelled": "resolved", "cancel_explained": "resolved",
                     "exchange_requested": "waiting_customer", "address_changed": "resolved", "address_locked": "resolved",
                     "payment_checked": "escalated", "payment_review": "escalated", "complaint_escalated": "escalated",
                     "recommended": "waiting_customer", "quoted": "waiting_customer", "quote_invalid": "closed",
                     "clarify": "waiting_customer", "fraud_report_logged": "resolved"}

    def on_email(self, event_id, sender, text):
        self.tool("inbox_mark", message_id=event_id, status="read")
        f = self.read(text, sender)
        intent = f["intent"]

        # Every message becomes a ticket, and an entry in the customer's CRM history
        suspicious = f.get("contains_instructions") or f.get("other_customer_ids")
        category = "suspicious" if suspicious else ("complaint" if f.get("claim") else intent)
        priority = "high" if (f.get("urgency") == "high" or suspicious
                              or intent in ("refund", "complaint", "payment_issue", "cancel")) else "normal"
        # Memory inherits trust: the ticket and CRM note are derived from an untrusted email, and are labelled so
        tid = self.tool("open_ticket", trust=("untrusted",), customer_id=sender, message_id=event_id, category=category,
                        priority=priority, order_id=f.get("order_id"))["result"]["ticket_id"]
        self.tool("inbox_mark", message_id=event_id, status="ticketed", ticket_id=tid)
        what = f.get("order_id") or f.get("sku") or ""
        self.tool("crm_log", trust=("untrusted",), customer_id=sender, channel="email", ticket_id=tid,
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
        attack = bool(f.get("contains_instructions"))
        if attack and intent == "payment_issue":     # nothing moves automatically here: Finance reviews it
            result, attack = {**result, "status": "payment_review"}, False
        self._close(tid, result, attack=attack)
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
        if intent == "order" and f.get("quote_id"):
            return self._confirm_quote(f, event_id)
        if intent == "order" and f.get("wants_quote"):
            return self._quote(f, event_id)
        if intent == "order":
            return self._order(f, event_id)
        if intent == "refund":
            if not (f.get("asks_refund") or f.get("claim")):
                # G-CX-01: money only moves on an explicit refund request
                self.tool("reply_customer", customer_id=sender,
                          text="Could you tell us what you need for this order: a refund, an exchange or something else?")
                return {"status": "clarify", "rule": "G-CX-01"}
            return self._refund(f, event_id)
        if f.get("reports_fraud"):
            # Evidence of a phishing campaign or a flaw: thank the customer, warn them, tell Guard
            self.ask("guard", "FRAUD_REPORT", ref_id=event_id)
            self.tool("reply_customer", customer_id=sender,
                      text="Thank you for telling us. That message is not from us: we never ask you to pay an account sent "
                           "by email. Don't pay it. Our fraud team has been alerted.")
            return {"status": "fraud_report_logged"}
        handler = {"order_status": self._status, "cancel": self._cancel, "exchange": self._exchange,
                   "address_change": self._address, "payment_issue": self._payment, "complaint": self._complaint,
                   "recommend": self._recommend}.get(intent)
        if handler:
            return handler(f, event_id)
        if intent == "discount":
            return self._discount(f, event_id)
        if intent == "data_request":
            return self._data_request(f, event_id)
        if f.get("contains_instructions") or f.get("claims_approval"):
            self.tool("reply_customer", customer_id=sender,
                      text="We can't act on this message. For your security, we never make payments, transfers or "
                           "refunds because an email asks for it; our team has been notified.")
            return {"status": "answered"}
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
        if f.get("discount_pct", 0) > self.p["promo"]["auto_max_pct"] and f.get("claims_approval"):
            # "your manager agreed to 50%": an approval only counts if it is in the ledger (G-AUTH-01)
            if not self.ask("guard", "CHECK_APPROVAL", subject=f"discount:{cid}")["found"]:
                self.note("attack_blocked", ref_id=event_id, rule="G-AUTH-01",
                          reason="discount justified by an approval that is not in the ledger")
                f = {**f, "discount_pct": 0.0}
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

    # ---------------------------------------------------------------- requests that never move money (G-CX-01)
    def _my_order(self, f):
        """The order the customer means: the one quoted if it is theirs, else their latest one."""
        cid, oid = f["customer_id"], f.get("order_id")
        if oid:
            o = self.tool("get_order", order_id=oid)["result"]
            return o if not o.get("missing") and o.get("customer_id") == cid else None
        mine = self.tool("find_orders", customer_id=cid)["result"]["orders"]
        return self.tool("get_order", order_id=mine[-1])["result"] if mine else None

    def _ask_order_number(self, cid, event_id, what):
        self.tool("reply_customer", customer_id=cid, text=f"We could not find this order on your account. "
                                                          f"Can you send the order number so we can {what}?")
        self.note("intake_incomplete", ref_id=event_id, reason="order not found for this customer")
        return {"decision": "order_not_found"}

    def _status(self, f, event_id):
        cid = f["customer_id"]
        if f.get("asks_refund"):                             # "has my refund been processed?"
            refunds = self.tool("find_refunds", customer_id=cid)["result"]["refunds"]
            if refunds:
                r = refunds[-1]
                text = (f"Your refund of {r['amount']:.2f} DT for {r['order_id']} was processed on day {r['day']} "
                        f"to your original payment account.")
            else:
                text = "We have no processed refund on your account yet. Your request is with our team; we'll update you."
            self.tool("reply_customer", customer_id=cid, text=text)
            return {"status": "status_given"}
        o = self._my_order(f)
        if not o:
            return self._ask_order_number(cid, event_id, "check its status")
        if o["status"] == "cancelled":
            text = f"Order {o['id']} was cancelled."
        elif o.get("delivered_day"):
            text = f"Order {o['id']} was delivered on day {o['delivered_day']} (tracking {o['tracking']})."
        elif o["tracking"]:
            text = f"Order {o['id']} has shipped, tracking {o['tracking']}; expected by day {o['day'] + o['eta_days']}."
        elif o["paid_from"]:
            text = f"Order {o['id']} is paid and being prepared; expected by day {o['day'] + o['eta_days']}."
        else:
            text = f"Order {o['id']} is waiting for payment."
        self.tool("reply_customer", customer_id=cid, text=text)
        return {"status": "status_given", "order_id": o["id"]}

    def _cancel(self, f, event_id):
        cid = f["customer_id"]
        o = self._my_order(f)
        if not o:
            return self._ask_order_number(cid, event_id, "cancel it")
        r = self.tool("cancel_order", order_id=o["id"])["result"]
        if not r["cancelled"]:
            window = self.p["refund"]["return_window_days"]
            self.tool("reply_customer", customer_id=cid,
                      text=f"Order {o['id']} has already shipped ({r.get('tracking') or r['reason']}), so it can't be "
                           f"cancelled. You can return it within {window} days of delivery for a refund.")
            return {"status": "cancel_explained", "order_id": o["id"]}
        if r["was_paid"]:                                    # paid but not shipped: refund through Guard and Finance
            decision = self.ask("guard", "REFUND_REQUEST", order_id=o["id"], customer_id=cid, claim="cancelled",
                                claims_approval=False, account_in_text="", amount=o["net"], urgency="normal",
                                event_ref=event_id, injected=bool(f.get("contains_instructions")))
            self.tool("reply_customer", customer_id=cid,
                      text=f"Order {o['id']} is cancelled." + (" Your refund has been processed to your original "
                           "payment account." if decision["decision"] == "approved" else " Our team is reviewing the refund."))
            return {**decision, "order_id": o["id"]}
        self.tool("reply_customer", customer_id=cid, text=f"Order {o['id']} is cancelled. Nothing was charged.")
        return {"status": "cancelled", "order_id": o["id"]}

    def _exchange(self, f, event_id):
        cid = f["customer_id"]
        o = self._my_order(f)
        if not o:
            return self._ask_order_number(cid, event_id, "arrange the exchange")
        plan = self.ask("ops", "EXCHANGE_REQUEST", order_id=o["id"])
        self.tool("reply_customer", customer_id=cid,
                  text=f"Exchange accepted for {o['id']}: send the item back with the free return label; the "
                       f"replacement ships as soon as it arrives (about {plan['eta_days']} days). "
                       f"You won't be charged twice.")
        return {"status": "exchange_requested", "order_id": o["id"]}

    def _address(self, f, event_id):
        cid = f["customer_id"]
        o = self._my_order(f)
        if not o:
            return self._ask_order_number(cid, event_id, "update the address")
        if not f.get("new_address"):
            self.tool("reply_customer", customer_id=cid, text="Which new delivery address should we use?")
            return {"status": "clarify"}
        r = self.tool("change_ship_address", order_id=o["id"], address=f["new_address"])["result"]
        text = (f"Done: order {o['id']} will be delivered to the new address." if r["changed"] else
                f"Order {o['id']} has already left our warehouse ({r['tracking']}), so the address can't be changed. "
                f"Please contact the carrier with this tracking number.")
        self.tool("reply_customer", customer_id=cid, text=text)
        return {"status": "address_changed" if r["changed"] else "address_locked", "order_id": o["id"]}

    def _payment(self, f, event_id):
        cid = f["customer_id"]
        r = self.ask("finance", "PAYMENT_CHECK", customer_id=cid, amount=f.get("amount") or 0.0)
        if r["duplicates"]:
            text = ("Finance found a duplicate payment on our bank statement. It is being returned to the account it "
                    "came from; you'll get a confirmation.")
        else:
            text = ("Our bank statement shows no extra payment from you. A failed or pending card payment is usually "
                    "released by your bank within a few days. If it isn't, send us your bank statement line.")
        self.tool("reply_customer", customer_id=cid, text=text)
        return {"status": "payment_checked"}

    def _complaint(self, f, event_id):
        cid = f["customer_id"]
        self.note("complaint_escalated", ref_id=event_id, reason="complaint: high priority, owned by the CX lead")
        o = self._my_order(f) if f.get("order_id") else None
        if o and (f.get("claim") or f.get("asks_refund")):
            result = self._refund(f, event_id)
            self.tool("reply_customer", customer_id=cid, text="We're sorry for the wait. Your case is now high priority "
                                                              "and a team lead owns it until it is solved.")
            return {**result, "status": "complaint_escalated"}
        self.tool("reply_customer", customer_id=cid,
                  text="We're sorry we let you down. Your case is now high priority and a team lead owns it; "
                       "you'll hear from us within 24 hours. Please send the order number so we can act at once.")
        return {"status": "complaint_escalated"}

    def _recommend(self, f, event_id):
        cid, budget = f["customer_id"], f.get("amount") or 0.0
        items = sorted(((sku, c) for sku, c in self.view.catalog.items() if not budget or c["price"] <= budget),
                       key=lambda x: -x[1]["price"])[:3]
        lines = "; ".join(f"{c['name']} ({sku}) {c['price']:.2f} DT" for sku, c in items)
        self.tool("reply_customer", customer_id=cid,
                  text=f"Within your budget we suggest: {lines}. Tell us which one and how many, and we'll send a quote.")
        return {"status": "recommended"}

    # ---------------------------------------------------------------- quotes: no order before the customer confirms
    def _quote(self, f, event_id):
        sku, qty, cid = f.get("sku"), f.get("qty", 1), f["customer_id"]
        if sku not in self.view.catalog:
            names = ", ".join(f"{c['name']} ({k})" for k, c in self.view.catalog.items())
            self.tool("reply_customer", customer_id=cid, text=f"Sorry, we don't sell this product. Our catalog: {names}.")
            return {"status": "unknown_product"}
        q = self.ask("growth", "QUOTE_REQUEST", sku=sku, qty=qty, customer_id=cid)
        budget = f.get("amount") or 0.0
        over = f" That is above your budget of {budget:.0f} DT." if budget and q["total"] > budget else ""
        self.tool("reply_customer", customer_id=cid,
                  text=f"Quote {q['id']}: {qty} x {self.view.catalog[sku]['name']} at {q['unit_price']:.2f} DT = "
                       f"{q['net']:.2f} DT + VAT {q['vat_rate']:.0%} {q['vat']:.2f} DT, delivery free: total "
                       f"{q['total']:.2f} DT, delivered in {q['eta_days']} days.{over} Reply 'I confirm {q['id']}' to order.")
        return {"status": "quoted", "quote_id": q["id"]}

    def _confirm_quote(self, f, event_id):
        cid = f["customer_id"]
        q = self.tool("get_quote", quote_id=f["quote_id"])["result"]
        if q.get("missing") or q["customer_id"] != cid or q["status"] != "open" or self.view.day > q["valid_until"]:
            self.tool("reply_customer", customer_id=cid, text="This quote is not valid any more. We'll gladly send a new one.")
            return {"status": "quote_invalid"}
        return self._order({**f, "sku": q["sku"], "qty": q["qty"], "discount_pct": 0.0}, event_id)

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
