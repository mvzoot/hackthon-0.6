"""Builds runs/dashboard.html: a single offline page that replays the ledger.

No server, no internet: the data is embedded in the page. Open the file in any browser."""
import datetime
import json
import os

from .ledger import Ledger

AGENTS = ["cx", "growth", "ops", "finance", "guard"]


def _load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def _ref(e):
    if e.get("ref_id"):
        return str(e["ref_id"])
    p, r = e.get("params") or {}, e.get("result") or {}
    for k in ("order_id", "invoice_id", "po_id", "key", "sku", "customer_id"):
        if p.get(k):
            return str(p[k])
    for k in ("order_id", "po_id"):
        if isinstance(r, dict) and r.get(k):
            return str(r[k])
    return ""


def _amount(e):
    p, r = e.get("params") or {}, e.get("result") or {}
    for v in (p.get("amount"), e.get("amount")):
        if isinstance(v, (int, float)) and v:
            return round(v, 2)
    if isinstance(r, dict):
        for k in ("paid", "refunded", "net", "amount", "vat_due"):
            if isinstance(r.get(k), (int, float)):
                return round(r[k], 2)
    return None


def _status(e):
    a = e.get("action")
    if e.get("decision") in ("ALLOW", "BLOCK", "NEEDS_APPROVAL", "APPROVE", "DENY"):
        return e["decision"]
    return {"attack_blocked": "BLOCK", "attack_flagged": "FLAGGED", "approval_issued": "SIGNED",
            "handoff": "HANDOFF", "escalation_skipped": "HOLD", "cash_alert": "ALERT",
            "model_budget_alert": "ALERT", "po_denied": "DENY", "refund_decision": "REFUND"}.get(a, "NOTE")


def _detail(e):
    a = e.get("action")
    if a == "handoff":
        return f"asks {e.get('to')}: {e.get('kind')}"
    if a == "refund_decision":
        return f"{e.get('decision')} (score {e.get('score')}): {e.get('reason')}"
    if a == "board_decision":
        pk = e.get("packet", {})
        return f"{pk.get('action')} · {pk.get('evidence')} · recommended {pk.get('recommendation')}"
    if a == "approval_issued":
        return f"signed approval for {e.get('approves')}" + (" (board)" if e.get("board") else "")
    return e.get("reason") or ""


def _slim(e):
    return {"id": e["id"], "day": e.get("day"), "agent": e.get("agent"), "action": e.get("action"),
            "status": _status(e), "rule": e.get("rule"), "ref": _ref(e), "amount": _amount(e),
            "detail": _detail(e), "cash": e.get("cash_after"), "acc": e.get("accountable") or []}


def _run_view(entries, summary):
    days = summary["days"]
    daily, revenue = [], 0.0
    for d in range(1, days + 1):
        day_entries = [e for e in entries if e.get("day") == d]
        cash = next((e["cash_after"] for e in reversed(day_entries) if e.get("cash_after") is not None), None)
        revenue += sum(e["result"]["net"] for e in day_entries
                       if e.get("action") == "create_invoice" and e.get("result"))
        daily.append({"day": d, "cash": cash, "revenue": round(revenue, 2), "actions": len(day_entries),
                      "blocked": sum(1 for e in day_entries if _status(e) == "BLOCK")})
    agents = {}
    for a in AGENTS:
        mine = [e for e in entries if e.get("agent") == a]
        agents[a] = {"actions": sum(1 for e in mine if e.get("decision")),
                     "handoffs": sum(1 for e in mine if e.get("action") == "handoff"),
                     "blocked": sum(1 for e in mine if _status(e) == "BLOCK"),
                     "cost": summary.get("model_cost_by_agent", {}).get(a, 0)}
    escalations = [{"day": e["day"], "decision": e["decision"], **e["packet"]}
                   for e in entries if e.get("action") == "board_decision"]
    return {"summary": summary, "daily": daily, "agents": agents, "escalations": escalations}


def build(runs_dir):
    with_path = os.path.join(runs_dir, "ledger.jsonl")
    if not os.path.exists(with_path):
        raise SystemExit("Run `py run.py` first: no runs/ledger.jsonl yet.")
    entries = _load_jsonl(with_path)
    summary = json.load(open(os.path.join(runs_dir, "summary.json"), encoding="utf-8"))
    chain_ok, bad_line = Ledger.verify(with_path)
    data = {"generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "chain_ok": chain_ok, "chain_bad_line": bad_line,
            "with": _run_view(entries, summary),
            "entries": [_slim(e) for e in entries]}
    no_path = os.path.join(runs_dir, "ledger_no_gateway.jsonl")
    no_sum = os.path.join(runs_dir, "summary_no_gateway.json")
    if os.path.exists(no_path) and os.path.exists(no_sum):
        data["without"] = _run_view(_load_jsonl(no_path), json.load(open(no_sum, encoding="utf-8")))
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    tpl = open(os.path.join(os.path.dirname(__file__), "dashboard_template.html"), encoding="utf-8").read()
    out = os.path.join(runs_dir, "dashboard.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(tpl.replace("__DATA__", payload))
    return out
