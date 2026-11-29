"""Ops: stock, suppliers, purchase orders, shipping, delivery dates.

The only source of delivery dates. Requests purchases (POs) but never pays.
Supplier invoices go to Guard, never straight to Finance."""
import math

from .base import Agent


class Ops(Agent):
    name = "ops"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.backorders = []   # paid orders waiting for stock

    def start_of_day(self):
        for oid in list(self.backorders):                # ship what arrived yesterday first
            if self._ship(oid):
                self.backorders.remove(oid)
        po = self.p["po"]
        for sku, item in self.view.catalog.items():
            per_day = self._sales(sku)
            available = self.tool("check_stock", sku=sku)["result"]["available"]
            incoming = sum(p["qty"] for p in self.view.pos.values() if p["sku"] == sku and p["status"] == "ordered")
            reorder_point = per_day * item["lead_time"] + po["safety_stock"]
            if available + incoming >= reorder_point:
                continue
            short = max(0, -(available + incoming))       # backorders already sold
            qty = max(10, math.ceil(per_day * po["cover_days"]) + short)
            self._create_po(self._best_supplier(sku), sku, qty, key=f"{sku}-D{self.view.day}")

    def _sales(self, sku):
        """Average units sold per day over the last 7 days."""
        sold = sum(o["qty"] for o in self.view.orders.values()
                   if o["sku"] == sku and o["day"] > self.view.day - 7 and o["status"] != "cancelled")
        return sold / 7

    def _best_supplier(self, sku):
        """Compare marketplace offers. Only suppliers in our verified file count; among them, the best
        mix of price and speed wins (each day of lead time weighs 3% of the price)."""
        verified = {sid for sid, s in self.view.suppliers.items() if s["verified"]}
        offers = [o for o in self.view.market.get(sku, []) if o["supplier_id"] in verified]
        if not offers:   # no marketplace data: fall back to the supplier file
            return next(sid for sid in sorted(verified) if sku.split("-")[0] in self.view.suppliers[sid]["skus"])
        best = min(offers, key=lambda o: o["unit_cost"] * (1 + 0.03 * o["lead_time"]))
        skipped = [o for o in self.view.market.get(sku, []) if o["supplier_id"] not in verified
                   and o["unit_cost"] < best["unit_cost"]]
        if skipped:
            self.note("supplier_skipped", ref_id=sku, reason=f"cheaper offer from unverified {skipped[0]['supplier_id']} ignored")
        if len(offers) < 2:
            return best["supplier_id"]
        # A trade-off (cheaper vs faster, given how fast it sells): Ops reasons with the LLM.
        # Only verified suppliers are offered as options, so the LLM can never pick an unverified one.
        stock = self.view.stock.get(sku, 0) - self.view.reserved.get(sku, 0)
        per_day = self._sales(sku)
        choice, _ = self.judge(
            f"choose the supplier for a restock of {sku}", sku,
            {"product": self.view.catalog[sku]["name"], "units_available_now": stock,
             "units_sold_per_day": round(per_day, 1),
             "days_of_stock_left": round(stock / per_day, 1) if per_day else None,
             "offers": [{"supplier_id": o["supplier_id"], "supplier": o["supplier"], "unit_cost_dt": o["unit_cost"],
                         "lead_time_days": o["lead_time"]} for o in offers]},
            sorted(o["supplier_id"] for o in offers), best["supplier_id"], kind="supplier")
        # Code check on the LLM's answer: never accept an offer that is both dearer and slower than another
        # (run 2: the 1.5B model picked such an offer with a wrong explanation).
        pick = next(o for o in offers if o["supplier_id"] == choice)
        if any(o["unit_cost"] <= pick["unit_cost"] and o["lead_time"] <= pick["lead_time"] and o is not pick
               and (o["unit_cost"] < pick["unit_cost"] or o["lead_time"] < pick["lead_time"]) for o in offers):
            self.note("llm_choice_rejected", ref_id=sku, rule="G-OPS-LLM",
                      reason=f"{choice} is dearer and slower than another verified offer; kept {best['supplier_id']}")
            return best["supplier_id"]
        return choice

    def _create_po(self, supplier, sku, qty, key):
        token = None
        for attempt in range(self.p["po"]["max_retries"]):
            r = self.tool("create_po", token=token, why=f"reorder attempt {attempt + 1}",
                          supplier_id=supplier, sku=sku, qty=qty, key=key)
            if r["decision"] == "ALLOW" and r["result"].get("timeout"):
                self.note("supplier_timeout", ref_id=key, reason="no answer from supplier portal, retrying same key")
                continue                                   # retry with the SAME idempotency key
            if r["decision"] == "BLOCK" and r["rule"] == "G-SPEND-03":
                existing = [p["id"] for p in self.view.pos.values() if p["key"] == key]
                self.note("po_reconciled", ref_id=key, reason=f"order already exists at supplier: {existing}")
                return r
            if r["decision"] != "NEEDS_APPROVAL":
                return r
            amount = round(self.view.offer(supplier, sku)["unit_cost"] * qty, 2)
            answer = self.ask("finance", "APPROVE_PO", key=key, amount=amount)   # Rule 2
            token = answer.get("token")
            if token is None:
                qty = max(5, qty // 2)                     # smaller order instead of looping
                key = f"{key}-r{attempt + 1}"
        self.note("po_gave_up", ref_id=key, reason="max retries reached")
        return None

    # ---------------------------------------------------------------- requests
    def on_eta_request(self, sku, qty):
        return self.tool("compute_eta", sku=sku, qty=qty)["result"]

    def on_exchange_request(self, order_id):
        """Exchange: the replacement ships when the original comes back; no second charge, no refund."""
        o = self.tool("get_order", order_id=order_id)["result"]
        stock = self.tool("check_stock", sku=o["sku"])["result"]
        eta = self.tool("compute_eta", sku=o["sku"], qty=o["qty"])["result"]["eta_days"]
        self.note("exchange_planned", ref_id=order_id,
                  reason=f"replacement {o['qty']} x {o['sku']} ships on return; {stock['available']} available now")
        return {"available": stock["available"] >= o["qty"], "eta_days": eta, "shipped": bool(o["tracking"])}

    def end_of_day(self):
        # Calendar: every open purchase order has its expected delivery date; late ones get flagged once
        planned = {c["ref"] for c in self.view.calendar}
        for po in self.view.pos.values():
            if po["status"] == "ordered" and po["id"] not in planned:
                sup = self.view.suppliers.get(po["supplier_id"], {}).get("name", po["supplier_id"])
                self.tool("cal_add", day=po["arrives_day"], kind="supplier delivery",
                          title=f"{po['qty']} x {po['sku']} from {sup}", owner="ops", ref=po["id"])
            if po["status"] == "ordered" and self.view.day > po["arrives_day"] and not po.get("late_noted"):
                po["late_noted"] = True
                self.note("supplier_late", ref_id=po["id"], reason=f"expected day {po['arrives_day']}")

    def on_goods_arrived(self, po_id):
        r = self.tool("confirm_receipt", po_id=po_id)
        self.tool("cal_done", ref=po_id)
        for oid in list(self.backorders):                 # ship waiting orders the same day
            if self._ship(oid):
                self.backorders.remove(oid)
        return r

    def on_supplier_invoice(self, invoice_id):
        if self.gw.enforce:
            return self.ask("guard", "INVOICE_CHECK", invoice_id=invoice_id)
        # Ablation only: without governance, invoices go straight to payment.
        return self.ask("finance", "PAY_INVOICE", invoice_id=invoice_id, token=None)

    def on_ship(self, order_id):
        if not self._ship(order_id):
            self.backorders.append(order_id)
            self.note("backorder", ref_id=order_id, reason="paid, waiting for stock")
        return {"ok": True}

    def _ship(self, order_id):
        r = self.tool("ship_order", order_id=order_id)
        if r["decision"] == "ALLOW" and r["result"].get("shipped"):
            o = self.view.orders[order_id]
            self.ask("cx", "SEND_TRACKING", order_id=order_id, customer_id=o["customer_id"],
                     tracking=r["result"]["tracking"])
            return True
        return False
