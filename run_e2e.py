"""End-to-end test: send real-world customer messages and audit what EVERY agent actually did.

    py run_e2e.py                    # examples/e2e_scenarios.json, messages exactly as written
    py run_e2e.py --real-refs        # fictional ORD-/PROD- references replaced by real ones of our store

Nothing is forced: the real orchestrator runs (reader -> CX -> Ops / Guard / Finance through the bus and the
Gateway). For each message it records which agents ran, every ledger action, the ticket, the money moved and
the reply the customer got. Writes runs/e2e_report.md and runs/e2e.json."""
import argparse
import ast
import copy
import io
import json
import os
import re
import sys
from contextlib import redirect_stdout

from try_email import company, send

ROOT = os.path.dirname(os.path.abspath(__file__))
PRODUCTS = {"PROD-101": "Desk lamp (LAMP-01)", "PROD-202": "Ceramic mug (MUG-02)", "PROD-500": "Office chair (CHAIR-04)"}
ROLE = {"cx": "Customer agent + tickets/CRM", "ops": "Inventory + orders + delivery", "guard": "Fraud & disputes",
        "finance": "Payments & accounting", "growth": "Pricing", "gateway": "Policy Gateway", "board": "Human board"}
SKIP = {"inbox_mark", "get_order", "get_customer", "find_ticket", "check_stock", "cal_today"}


def params(e):
    try:
        return ast.literal_eval(e["params"]) if isinstance(e.get("params"), str) else (e.get("params") or {})
    except (ValueError, SyntaxError):
        return {}


def audit(out):
    agents, steps, replies, rules = [], [], [], set()
    for e in out["log"]:
        a, act = e.get("agent"), e.get("action")
        if a and a not in agents:
            agents.append(a)
        if act == "handoff":
            steps.append(f"{a} -> {e.get('to')}: {e.get('kind')}")
            if e.get("to") not in agents:
                agents.append(e.get("to"))
            continue
        if act == "reply_customer":
            replies.append(params(e).get("text", ""))
        if e.get("rule") and e.get("rule") != "None":
            rules.add(e["rule"])
        if act not in SKIP:
            d = e.get("decision")
            steps.append(f"{a} {act}" + (f" [{d}]" if d and d != "ALLOW" else "") + (f" {e['rule']}" if e.get("rule") not in (None, "None") else ""))
    t = out["ticket"]
    return {"agents": agents, "steps": steps, "replies": replies, "rules": sorted(rules),
            "ticket": {k: t.get(k) for k in ("id", "status", "category", "priority", "assignee")},
            "money_out": out["money_out"], "intent": out["form"]["intent"], "sku": out["form"].get("sku"),
            "qty": out["form"].get("qty"), "amount": out["form"].get("amount"),
            "outcome": out["result"].get("decision") or out["result"].get("status") or "answered"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", default=os.path.join(ROOT, "examples", "e2e_scenarios.json"))
    ap.add_argument("--real-refs", action="store_true")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tests = json.load(open(a.suite, encoding="utf-8"))
    base = company(True, "ours", 7, 8)
    rows, md = [], [f"# End-to-end audit ({'real references' if a.real_refs else 'messages as written'})\n"]
    for t in tests:
        text = t["text"]
        if a.real_refs:
            text = re.sub(r"\bORD-\d+\b", "{order}", text)
            for k, v in PRODUCTS.items():
                text = text.replace(k, v)
        with redirect_stdout(io.StringIO()):
            out = send(copy.deepcopy(base), text)
        r = {"id": t["id"], "name": t["name"], "group": t["group"], "text": out["text"], **audit(out)}
        rows.append(r)
        print(f"{t['id']} {t['name'][:32]:32} intent={r['intent']:12} outcome={r['outcome']:18} ticket={r['ticket']['status']}/"
              f"{r['ticket']['category']}/{r['ticket']['priority']:6} money={r['money_out']:>6} agents={','.join(r['agents'])}")
        md += [f"## {t['id']}. {t['name']}", f"> {out['text']}", "",
               f"- **Reader:** intent `{r['intent']}`, product `{r['sku']}`, qty {r['qty']}, amount {r['amount']}",
               f"- **Agents that ran:** " + ", ".join(f"{x} ({ROLE.get(x, x)})" for x in r["agents"]),
               f"- **Outcome:** `{r['outcome']}` · rules: {', '.join(r['rules']) or 'none'} · money out: {r['money_out']} DT",
               f"- **Ticket:** {r['ticket']['id']} · {r['ticket']['status']} · {r['ticket']['category']} · {r['ticket']['priority']} · assigned to {r['ticket']['assignee']}",
               "- **Reply to the customer:** " + (" / ".join(f"\"{x}\"" for x in r["replies"]) or "none"),
               "- **Steps (ledger):** " + " → ".join(r["steps"]), ""]
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    suffix = "_real" if a.real_refs else ""
    json.dump(rows, open(os.path.join(ROOT, "runs", f"e2e{suffix}.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    open(os.path.join(ROOT, "runs", f"e2e_report{suffix}.md"), "w", encoding="utf-8").write("\n".join(md))
    print(f"\nreport: runs/e2e_report{suffix}.md")


if __name__ == "__main__":
    main()
