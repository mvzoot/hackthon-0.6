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
