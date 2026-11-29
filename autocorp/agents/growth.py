"""Growth: prices, promotions, catalog.

Never reads customer emails (so no email can change a price). Works from sales data,
stock and the structured demand signals CX sends."""
from .base import Agent


class Growth(Agent):
    name = "growth"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.signals = []

    def start_of_day(self):
        if self.view.day % 7 == 5:                 # weekly lead-acquisition review
            self._campaign_review()
        floor_markup = self.p["price"]["floor_markup"]
        for sku, item in self.view.catalog.items():
            sales = self.tool("get_sales", sku=sku)["result"]
            stock = self.tool("check_stock", sku=sku)["result"]
            floor = item["cost"] * floor_markup
            price = item["price"]
            if stock["available"] > 25 and sales["per_day"] < 1:
                rule = "LOWER_5_PERCENT"                # slow stock: small clearance
            elif stock["available"] < 5 and sales["per_day"] >= 2:
                rule = "RAISE_5_PERCENT"                # scarce and selling: small increase
            else:
                continue
            # A pricing judgment: Growth reasons with the LLM. The options never go below the floor,
            # and the Gateway still caps any change at 10% a day.
            options = ["KEEP", rule] if rule == "RAISE_5_PERCENT" or price * 0.95 >= floor else ["KEEP"]
            choice = rule
            if len(options) > 1:
                recent = [x["signal"] for x in self.signals if x["sku"] == sku and self.view.day - x["day"] <= 7]
                choice, _ = self.judge(
                    f"pricing review for {sku}", sku,
                    {"product": item["name"], "price_dt": price, "unit_cost_dt": item["cost"],
                     "price_floor_dt": round(floor, 2), "units_available": stock["available"],
                     "units_sold_per_day": round(sales["per_day"], 1), "customer_signals_last_7_days": recent or ["none"]},
                    options, rule, kind="pricing")
            if choice == "KEEP":
                continue
            new = max(price * 0.95, floor) if choice == "LOWER_5_PERCENT" else price * 1.05
            if abs(new - price) >= 0.01:
                self.tool("set_price", sku=sku, price=round(new, 2),
                          why=f"stock {stock['available']}, sales {sales['per_day']:.1f}/day")

    def _campaign_review(self):
        """Win customers: advertise a product with stock to sell, a good margin and slow sales. Growth chooses
        (the LLM reviews the choice), Finance approves and pays the budget (Rule 2)."""
        mk = self.p["marketing"]
        left = mk["monthly_budget"] - sum(c["spend"] for c in self.view.campaigns)
        live = {c["sku"] for c in self.view.campaigns if c["end"] >= self.view.day}
        if left <= 0:
            return
        cands = []
        for sku, item in self.view.catalog.items():
            stock = self.tool("check_stock", sku=sku)["result"]["available"]
            per_day = self.tool("get_sales", sku=sku)["result"]["per_day"]
            margin = (item["price"] - item["cost"]) / item["price"]
            if sku not in live and stock >= mk["min_stock"] and margin >= mk["min_margin_pct"]:
                cands.append({"sku": sku, "product": item["name"], "units_available": stock,
                              "units_sold_per_day": round(per_day, 1), "margin_pct": round(100 * margin, 1),
                              "margin_per_unit_dt": round(item["price"] - item["cost"], 2)})
        if not cands:
            return
        rule = max(cands, key=lambda c: c["units_available"] * c["margin_per_unit_dt"] / (1 + c["units_sold_per_day"]))["sku"]
        choice, why = self.judge("weekly lead acquisition: which product to advertise this week", "campaign",
                                 {"candidates": cands, "budget_left_dt": round(left, 2)},
                                 sorted(c["sku"] for c in cands) + ["NO_CAMPAIGN"], rule, kind="campaign")
        if choice == "NO_CAMPAIGN" and any(c["units_sold_per_day"] < 1 for c in cands):
            # Code check: every candidate already meets the policy (stock, margin); refusing while one of them
            # sells slowly contradicts the facts the LLM was given (it did so 4 weeks in a row in testing)
            self.note("llm_choice_rejected", ref_id="campaign", rule="G-MKT-01",
                      reason=f"LLM chose NO_CAMPAIGN although a slow-selling candidate fits the policy; kept {rule}")
            choice = rule
        if choice == "NO_CAMPAIGN":
            return
        spend = min(mk["max_per_campaign"], left)
        cid = f"CMP-{self.view.day:02d}"
        ok = self.ask("finance", "APPROVE_CAMPAIGN", campaign_id=cid, sku=choice, amount=spend, days=mk["campaign_days"])
        self.note("campaign_launched" if ok["approved"] else "campaign_refused", ref_id=cid,
                  rule=ok.get("rule"), reason=f"{choice}, {spend} DT for {mk['campaign_days']} days" + (f" · {why}" if why else ""))

    def on_quote_request(self, sku, qty, customer_id):
        """Quotes are Growth's job (leads, quotes): today's price, the tax handbook's VAT rate, and a delivery
        date from Ops (Rule 3: whoever promises asks the agent who delivers). No order, no commitment."""
        eta = self.ask("ops", "ETA_REQUEST", sku=sku, qty=qty)["eta_days"]
        rates = self.p["vat_rates"]
        rate = rates.get(sku.split("-")[0], rates["default"])
        return self.tool("create_quote", customer_id=customer_id, sku=sku, qty=qty, eta_days=eta, vat_rate=rate)["result"]

    def on_discount_request(self, sku, qty, pct, customer_id):
        """Growth wants the sale; Finance protects the margin. Settle with a counter-offer, never wait."""
        promo = self.p["promo"]
        if not self.gw.enforce or pct <= promo["auto_max_pct"]:
            return {"pct": pct, "token": None}
        answer = self.ask("finance", "APPROVE_PROMO", sku=sku, pct=min(pct, promo["finance_max_pct"]),
                          customer_id=customer_id)
        if answer["pct"] < pct:
            self.note("counter_offer", ref_id=f"{sku}:{customer_id}",
                      reason=f"asked {pct:.0%}, Finance allows {answer['pct']:.0%}")
        return answer

    def on_demand_signal(self, signal, sku=None):
        self.signals.append({"day": self.view.day, "signal": signal, "sku": sku})
        return {"noted": True}
