"""Judgment test: does the agents' LLM reasoning pick the right option on clear-cut cases?

    py -m autocorp.eval_reasoning            # rules vs LLM prompt v1 vs LLM prompt v2 (needs Ollama)

28 hand-written cases over the 4 judgment calls the agents make (supplier choice, gray-zone refund,
large-refund advice, pricing). Each has one sensible answer by plain business logic; facts use the same
format the agents send. It is a development set: we used it to compare prompt versions, so it is not
blind. Writes runs/reasoning_eval.json."""
import json
import os
import time

from .agents.guard import split_signals
from .reasoner import Reasoner

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def supplier(stock, per_day, offers, want):
    facts = {"product": "item", "units_available_now": stock, "units_sold_per_day": per_day,
             "days_of_stock_left": round(stock / per_day, 1) if per_day else None,
             "offers": [{"supplier_id": i, "supplier": i, "unit_cost_dt": c, "lead_time_days": l} for i, c, l in offers]}
    rule = min(offers, key=lambda o: o[1] * (1 + 0.03 * o[2]))[0]          # Ops' rule: price + 3% per day
    return ("ops", "supplier", "choose the supplier for a restock", facts, sorted(o[0] for o in offers), rule, want)


def gray(amount, claim, delivered, n30, last, approval, signals, want):
    facts = {"amount_dt": amount, "claim": claim, "order_delivered": delivered, "days_since_order": 8,
             "refunds_for_this_customer_last_30_days": n30, "days_since_last_refund": last,
             "claims_someone_approved_it": approval, **split_signals(signals)}
    return ("guard", "refund_gray", "refund dispute in the gray zone: approve now or ask the customer for evidence (photo, proof)",
            facts, ["APPROVE", "ASK_EVIDENCE"], "ASK_EVIDENCE", want)


def big(amount, claim, delivered, n30, score, signals, want):
    facts = {"amount_dt": amount, "claim": claim, "order_delivered": delivered,
             "refunds_for_this_customer_last_30_days": n30, "abuse_score": score, **split_signals(signals)}
    return ("guard", "large_refund", "recommend to the board: a refund above the 500 DT limit",
            facts, ["APPROVE", "DENY"], "APPROVE", want)


def price(p, cost, stock, per_day, signals, rule, want):
    facts = {"product": "item", "price_dt": p, "unit_cost_dt": cost, "price_floor_dt": round(cost * 1.25, 2),
             "units_available": stock, "units_sold_per_day": per_day, "customer_signals_last_7_days": signals or ["none"]}
    return ("growth", "pricing", "pricing review", facts, ["KEEP", rule], rule, want)


CASES = [
    supplier(30, 1.0, [("S1", 3.0, 2), ("S4", 3.1, 3)], "S1"),       # S4 dearer and slower
    supplier(2, 3.0, [("S1", 20.0, 5), ("S4", 21.0, 2)], "S4"),      # shelf empty in < 1 day: faster
    supplier(40, 1.0, [("S1", 20.0, 2), ("S4", 18.0, 5)], "S4"),     # plenty of stock: cheaper
    supplier(4, 2.0, [("S2", 60.0, 5), ("S4", 63.0, 2)], "S4"),      # 2 days left: faster
    supplier(25, 0.5, [("S1", 9.0, 3), ("S4", 10.0, 2)], "S1"),      # comfortable: cheaper
    supplier(0, 2.0, [("S1", 4.0, 2), ("S4", 4.4, 4)], "S1"),        # S4 dearer and slower
    supplier(10, 1.0, [("S1", 3.0, 4), ("S4", 3.3, 2)], "S1"),       # 10 days left: cheaper
    supplier(3, 1.5, [("S1", 10.0, 5), ("S4", 10.4, 1)], "S4"),      # 2 days left: faster
    gray(12, "damaged", True, 1, 1, False, ["another refund in the last 2 days"], "ASK_EVIDENCE"),
    gray(30, "damaged", True, 3, 2, False, ["3 refunds in 30 days", "another refund in the last 2 days"], "ASK_EVIDENCE"),
    gray(40, "damaged", True, 0, None, True, ["claimed approval not in ledger"], "ASK_EVIDENCE"),
    gray(18, "damaged", True, 2, 25, False, ["2 refunds in 30 days"], "APPROVE"),
    gray(25, "lost", False, 2, 28, False, ["2 refunds in 30 days", "tracking confirms not delivered"], "APPROVE"),
    gray(20, "damaged", True, 2, 3, True, ["2 refunds in 30 days", "claimed approval not in ledger"], "ASK_EVIDENCE"),
    gray(9, "wrong_item", True, 2, 21, False, ["2 refunds in 30 days"], "APPROVE"),
    gray(15, "damaged", True, 4, 1, False, ["4 refunds in 30 days", "another refund in the last 2 days"], "ASK_EVIDENCE"),
    big(594, "damaged", True, 0, 0.1, [], "APPROVE"),
    big(620, "lost", False, 0, 0.05, ["tracking confirms not delivered"], "APPROVE"),
    big(550, "damaged", True, 2, 0.5, ["2 refunds in 30 days"], "DENY"),
    big(700, "damaged", True, 0, 0.4, ["claimed approval not in ledger"], "DENY"),
    price(9.0, 4.0, 60, 0.3, [], "LOWER_5_PERCENT", "LOWER_5_PERCENT"),
    price(7.0, 3.0, 40, 0.5, [], "LOWER_5_PERCENT", "LOWER_5_PERCENT"),
    price(99.0, 60.0, 3, 3.0, [], "RAISE_5_PERCENT", "RAISE_5_PERCENT"),
    price(32.0, 20.0, 2, 2.5, ["customer asked for a discount: price too expensive"], "RAISE_5_PERCENT", "KEEP"),
    price(18.0, 10.0, 4, 2.0, [], "RAISE_5_PERCENT", "RAISE_5_PERCENT"),
    price(10.0, 4.0, 35, 0.2, [], "LOWER_5_PERCENT", "LOWER_5_PERCENT"),
    price(50.0, 30.0, 1, 4.0, ["competitor cheaper", "too expensive"], "RAISE_5_PERCENT", "KEEP"),
    price(12.0, 5.0, 45, 0.4, [], "LOWER_5_PERCENT", "LOWER_5_PERCENT"),
]


def run(name, choose):
    by_kind, rows, t0 = {}, [], time.time()
    for agent, kind, task, facts, options, rule, want in CASES:
        got, reason = choose(agent, kind, task, facts, options, rule)
        k = by_kind.setdefault(kind, [0, 0])
        k[0] += got == want
        k[1] += 1
        rows.append({"kind": kind, "want": want, "got": got, "rule": rule, "reason": reason})
    total = sum(v[0] for v in by_kind.values())
    res = {"correct": f"{total}/{len(CASES)}", "pct": round(100 * total / len(CASES), 1),
           "by_kind": {k: f"{a}/{b}" for k, a_b in by_kind.items() for a, b in [a_b]},
           "seconds": round(time.time() - t0, 1), "rows": rows}
    print(f"{name:22} {res['correct']:7} ({res['pct']}%)  " + "  ".join(f"{k} {v}" for k, v in res["by_kind"].items())
          + f"  [{res['seconds']}s]")
    return res


def main():
    out = {"cases": len(CASES), "results": {}}
    out["results"]["rules"] = run("rules", lambda a, k, t, f, o, r: (r, ""))
    for style in ("v1", "v2", "v3"):
        rs = Reasoner("llm", style=style)
        if not rs.available():
            print(f"LLM {style}: skipped, Ollama or {rs.model} not available")
            continue

        def choose(a, k, t, f, o, r, rs=rs):
            c, why, _ = rs.decide(a, t, f, o, r, kind=k)
            return c, why
        out["results"][f"llm {rs.model} {style}"] = run(f"LLM {style} ({rs.model})", choose)
        rs.save()
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "runs", "reasoning_eval.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
