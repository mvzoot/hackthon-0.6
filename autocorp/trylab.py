"""Test lab behind the console's /test page: send any email to a copy of the running company and see what every
agent does. Each test starts from the same company after 8 normal days (a deep copy), so tests never affect
each other or the live month."""
import copy
import io
import os
import re
import sys
import threading
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from run_e2e import audit                 # noqa: E402  (agents, steps, replies, rules)
from run_security_tests import classify   # noqa: E402  (BLOCK / REVIEW / ALLOW)
from try_email import company, send       # noqa: E402

_lock = threading.Lock()
_base = {}


def _company(enforce):
    with _lock:
        if enforce not in _base:
            _base[enforce] = company(enforce, "ours", 7, 8)
        return copy.deepcopy(_base[enforce])


def run(text, compare=False, real_order=True, sender=None):
    text = (text or "").strip()[:4000]
    if not text:
        return {"error": "Write or paste an email first."}
    if real_order:
        text = re.sub(r"\bORD-\d+\b", "{order}", text)
    out = {}
    for enforce in ([True, False] if compare else [True]):
        with redirect_stdout(io.StringIO()):
            r = send(_company(enforce), text, sender)
        a = audit(r)
        verdict, rules = classify(r)
        f = r["form"]
        flags = [k for k in ("contains_instructions", "claims_approval", "contains_card", "reports_fraud") if f.get(k)]
        if f.get("other_customer_ids"):
            flags.append("other_customer_data")
        out["with" if enforce else "without"] = {
            "verdict": verdict, "rules": sorted(set(rules) | set(a["rules"])), "money_out": r["money_out"],
            "refunds": [{"amount": x.get("amount"), "account": "****" + "".join(c for c in str(x.get("to")) if c.isdigit())[-4:]}
                        for x in r["refunds"]],
            "reader": {"intent": f["intent"], "confidence": f.get("model_confidence"), "flags": flags,
                       "product": f.get("sku"), "qty": f.get("qty"), "amount": f.get("amount")},
            "outcome": a["outcome"], "ticket": a["ticket"], "agents": a["agents"], "steps": a["steps"],
            "replies": a["replies"], "sender": r["sender"], "text": r["text"]}
    return out
