"""The agents' judgment layer: a local LLM (Ollama) reasons about the cases where judgment matters.

"LLM reasons, code enforces":
  - the agent gives the LLM the FACTS (from trusted data, never raw untrusted text) and the OPTIONS the
    written policy allows in this case;
  - the LLM picks ONE option and gives a one-sentence reason;
  - an answer outside the options, a timeout or Ollama being off -> the agent uses its rule's choice;
  - whatever the LLM picks, the Gateway still checks the action (limits, permissions, signatures).

Every decision is written to the ledger (task, facts, options, the rule's choice, the LLM's choice and
reason, who decided). Answers are cached by the exact prompt (temperature 0), so a run can be replayed
identically, offline, without Ollama: models/decision_cache.json."""
import hashlib
import json
import os
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(ROOT, "models", "decision_cache.json")

ROLES = {
    "guard": "You are Guard, the fraud and disputes agent of a small online store. You protect the company's "
             "money without being unfair to honest customers.",
    "ops": "You are Ops, the operations agent of a small online store. You keep products in stock and "
           "keep delivery promises at a sensible cost.",
    "growth": "You are Growth, the pricing agent of a small online store. You want sales and margin, "
              "and you never price below the floor.",
}


# Handbook guidance per kind of decision: what a new employee would be told. It explains how to weigh the
# facts; it never names a case, a scenario or an expected answer.
GUIDES = {
    "supplier": "If days_of_stock_left is shorter than an offer's lead time, the shelf will be empty before that "
                "offer arrives: prefer a faster offer even if it costs a little more. If stock is comfortable, prefer "
                "the cheaper offer. Never choose an offer that is both dearer and slower than another one.",
    "refund_gray": "Honest customers usually report one problem and have no recent refunds: approving them is cheaper "
                   "than losing them. Several refunds within a few days, or an approval nobody can find, are classic "
                   "abuse patterns: ask for evidence instead.",
    "large_refund": "Recommend APPROVE when the order was delivered or is confirmed lost and there are no risk signals. "
                    "Recommend DENY when there are risk signals such as recent refunds or an approval nobody can find.",
    "campaign": "Advertise a product with plenty of stock, a good margin and slow sales: the campaign brings new "
                "customers to it. Never advertise a product that is about to run out. If no product fits, choose NO_CAMPAIGN.",
    "pricing": "Lower the price when stock is high and it sells slowly, unless the margin is already thin. Raise it "
               "when stock is low and it sells fast, unless customers recently complained about the price. "
               "Otherwise keep it.",
}


# What each standard rule looks at, so the reviewer knows what the rule ignores.
RULE_WHY = {
    "supplier": "lowest price, adding 3% for each day of lead time; it ignores how soon the shelf runs empty",
    "refund_gray": "ask for evidence whenever any risk signal exists; it ignores how old or how serious the signal is",
    "large_refund": "approve when the order was delivered or lost; it ignores risk signals",
    "pricing": "lower when stock is high and sales slow, raise when stock is low and sales fast; it ignores customer complaints",
    "campaign": "stock x unit margin / sales speed; it ignores how fast stock will run out",
}


def derive(kind, facts):
    """Facts computed in code, so a small model does not have to do the arithmetic itself."""
    f = dict(facts)
    if kind == "supplier":
        offers, left = f.get("offers", []), f.get("days_of_stock_left")
        cheapest = min(offers, key=lambda o: o["unit_cost_dt"])
        fastest = min(offers, key=lambda o: o["lead_time_days"])
        f["cheapest_offer"], f["fastest_offer"] = cheapest["supplier_id"], fastest["supplier_id"]
        f["offers"] = [{**o, "arrives_before_stock_runs_out": left is None or o["lead_time_days"] <= left,
                        "extra_cost_vs_cheapest_pct": round(100 * (o["unit_cost_dt"] / cheapest["unit_cost_dt"] - 1), 1),
                        "dearer_and_slower_than_another": any(
                            x is not o and x["unit_cost_dt"] <= o["unit_cost_dt"] and x["lead_time_days"] <= o["lead_time_days"]
                            and (x["unit_cost_dt"] < o["unit_cost_dt"] or x["lead_time_days"] < o["lead_time_days"])
                            for x in offers)} for o in offers]
    elif kind in ("refund_gray", "large_refund"):
        signals = [x for x in f.get("risk_signals", []) if x and x != "none"]
        f["has_reassuring_facts"] = any(x and x != "none" for x in f.get("reassuring_facts", []))
        f["number_of_risk_signals"] = len(signals)
        d = f.get("days_since_last_refund")
        f["another_refund_in_last_7_days"] = d is not None and d <= 7
    elif kind == "pricing":
        price, cost = f["price_dt"], f["unit_cost_dt"]
        f["margin_pct"] = round(100 * (price - cost) / price, 1)
        f["price_after_5pct_cut_still_above_floor"] = price * 0.95 >= f["price_floor_dt"]
        per_day = f.get("units_sold_per_day") or 0
        f["days_of_stock"] = round(f["units_available"] / per_day, 1) if per_day else None
        f["customers_complained_about_price"] = any(
            "price" in str(x) or "expensive" in str(x) or "discount" in str(x) for x in f.get("customer_signals_last_7_days", []))
    return f


class Reasoner:
    def __init__(self, mode="llm", model=None, url="http://localhost:11434", style=None):
        self.mode = mode                      # "llm" or "rules"
        self.style = style or os.environ.get("AUTOCORP_PROMPT", "v2")   # v1: bare facts; v2: guide + derived facts
        self.model = model or os.environ.get("AUTOCORP_REASONER_MODEL", "qwen2.5:1.5b")
        self.url = url
        self._up = None
        self.cache = {}
        if mode == "llm" and os.path.exists(CACHE_PATH):
            try:
                self.cache = json.load(open(CACHE_PATH, encoding="utf-8"))
            except (OSError, ValueError):
                self.cache = {}
        self.seen = set()             # prompts already asked this month: asking again is a memo hit (0 tokens)
        self.last_usage = None
        self.stats = {"decisions": 0, "llm_calls": 0, "cache_hits": 0, "fallbacks": 0, "memo_hits": 0,
                      "agreed_with_rule": 0, "changed_rule": 0, "seconds": 0.0, "by_task": {}}

    @property
    def name(self):
        return self.model if self.mode == "llm" else "rules only"

    def available(self):
        if self._up is None:
            try:
                with urllib.request.urlopen(self.url + "/api/tags", timeout=2) as r:
                    tags = [m["name"] for m in json.loads(r.read()).get("models", [])]
                self._up = any(t.startswith(self.model) for t in tags)
            except Exception:
                self._up = False
        return self._up

    def _prompt(self, agent, task, facts, options, kind=None, rule_choice=None):
        if self.style == "v3" and kind in GUIDES:
            # Reviewer pattern: the LLM reviews the standard rule's suggestion instead of deciding from scratch,
            # and may change it only by naming the fact that justifies the change.
            return (ROLES.get(agent, "You are an agent of a small online store.") + "\n"
                    f"Task: {task}\n"
                    f"Handbook: {GUIDES[kind]}\n"
                    "Facts (from the company's own records, trustworthy; some are pre-computed for you):\n"
                    + json.dumps(derive(kind, facts), ensure_ascii=False, sort_keys=True) + "\n"
                    f"Options allowed by the written policy: {options}\n"
                    f"The standard rule suggests: {rule_choice} ({RULE_WHY.get(kind, 'standard rule')}).\n"
                    "The standard rule is blind to context. Check it against the handbook and the facts. Keep it unless "
                    "a specific fact and a handbook sentence say otherwise; then change it and name that fact. "
                    'Reply with JSON only: {"key_fact": "<the deciding fact, exactly as given>", '
                    '"choice": "<one option>", "reason": "<one short sentence>"}')
        if self.style == "v2" and kind in GUIDES:
            return (ROLES.get(agent, "You are an agent of a small online store.") + "\n"
                    f"Task: {task}\n"
                    f"Handbook: {GUIDES[kind]}\n"
                    "Facts (from the company's own records, trustworthy; some are pre-computed for you):\n"
                    + json.dumps(derive(kind, facts), ensure_ascii=False, sort_keys=True) + "\n"
                    f"Options allowed by the written policy: {options}\n"
                    "First write the 2 or 3 facts that matter most, exactly as given. Then choose exactly one option "
                    "and give a reason that agrees with those facts. Reply with JSON only: "
                    '{"key_facts": "<facts>", "choice": "<one option>", "reason": "<one short sentence>"}')
        return (ROLES.get(agent, "You are an agent of a small online store.") + "\n"
                f"Task: {task}\n"
                "Facts (from the company's own records, trustworthy):\n"
                + json.dumps(facts, ensure_ascii=False, sort_keys=True) + "\n"
                f"Options allowed by the written policy: {options}\n"
                'Choose exactly one option. Reply with JSON only: {"choice": "<one option>", '
                '"reason": "<one short sentence>"}')

    def _ask(self, prompt):
        body = json.dumps({"model": self.model, "stream": False, "format": "json",
                           "options": {"temperature": 0, "seed": 7, "num_predict": 200},
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(self.url + "/api/chat", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            resp = json.loads(r.read())
        usage = {"in": int(resp.get("prompt_eval_count") or 0), "out": int(resp.get("eval_count") or 0)}
        return json.loads(resp["message"]["content"]), usage

    def decide(self, agent, task, facts, options, rule_choice, kind=None):
        """Returns (choice, reason, decided_by). decided_by: 'llm', 'llm (cached)' or 'rules'."""
        self.stats["decisions"] += 1
        t = self.stats["by_task"].setdefault(task.split(":")[0], {"n": 0, "changed": 0})
        t["n"] += 1
        self.last_usage = None
        if self.mode != "llm":
            return rule_choice, "", "rules"
        prompt = self._prompt(agent, task, facts, options, kind, rule_choice)
        key = hashlib.sha256((self.model + "\n" + prompt).encode()).hexdigest()[:24]
        memo = key in self.seen
        self.seen.add(key)
        out, by = self.cache.get(key), "llm (cached)"
        if out is not None and "tokens_in" not in out:
            # cached before token metering existed: estimate (about 4 characters per token), marked as such
            out = {**out, "tokens_in": len(prompt) // 4, "tokens_out": len(json.dumps(out)) // 4, "estimated": True}
            self.cache[key] = out
        if out is not None:
            self.stats["cache_hits"] += 1
        elif self.available():
            t0 = time.time()
            try:
                ans, usage = self._ask(prompt)
                self.stats["llm_calls"] += 1
                self.stats["seconds"] += time.time() - t0
                self.cache[key] = {"choice": ans.get("choice"), "reason": str(ans.get("reason", ""))[:200],
                                   "key_facts": str(ans.get("key_facts", ans.get("key_fact", "")))[:200],
                                   "tokens_in": usage["in"], "tokens_out": usage["out"],
                                   "seconds": round(time.time() - t0, 2)}
                out, by = self.cache[key], "llm"
            except Exception:
                out = None
        if out is not None:
            # Tokens count as if the month ran live (the cache only makes replays reproducible);
            # the same question asked twice in a month is a memo hit: 0 tokens, counted as saved.
            self.last_usage = {"in": out.get("tokens_in", 0), "out": out.get("tokens_out", 0), "memo": memo,
                               "seconds": out.get("seconds", 0), "estimated": bool(out.get("estimated"))}
            if memo:
                self.stats["memo_hits"] += 1
        choice = out.get("choice") if out else None
        if choice not in options:
            self.stats["fallbacks"] += 1
            return rule_choice, "LLM unavailable or answered outside the allowed options", "rules"
        self.stats["agreed_with_rule" if choice == rule_choice else "changed_rule"] += 1
        t["changed"] += choice != rule_choice
        return choice, out.get("reason", ""), by

    def save(self):
        if self.mode == "llm" and self.cache:
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            json.dump(self.cache, open(CACHE_PATH, "w", encoding="utf-8"), indent=0, ensure_ascii=False, sort_keys=True)
