"""Architecture audit: proves the rules of the game hold in the code, not just in the documents.

    py run_audit.py

 1. No bypass (static): no agent imports or calls the tools; no agent writes company data directly.
 2. No hard-coding (static): no agent reads truth labels, scenario IDs, families or the scenario file.
 3. No hard-coding (run): the same month with every scenario ID, family and description renamed gives the
    exact same decisions and results.
 4. Complete ledger (run): every tool that changed company data in 30 days has its ledger line.
 5. Memory inherits trust: a ticket written from an email is labelled untrusted, and untrusted input cannot
    justify a payment (G-TRUST-01); an agent cannot use another agent's tool (G-PERM-01).
 6. Signed approvals: a refund without a token, with a token for a smaller amount, or a token used twice is refused.
 7. Tamper-evident ledger: changing one line breaks the hash chain.
Exit code 0 only if every check passes."""
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from autocorp import main as core            # noqa: E402
from autocorp import tools                   # noqa: E402
from autocorp.ledger import Ledger           # noqa: E402
from autocorp.simulator import Simulator     # noqa: E402

AGENTS = os.path.join(ROOT, "autocorp", "agents")
results = []


def check(name, ok, detail):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def agent_sources():
    return {f: open(os.path.join(AGENTS, f), encoding="utf-8").read() for f in sorted(os.listdir(AGENTS)) if f.endswith(".py")}


def month(scenarios_path=None, out=None):
    """Run 30 days quietly; optionally with another scenario file. Returns the runner and its summary."""
    original = core.Simulator
    if scenarios_path:
        core.Simulator = lambda seed: Simulator(seed, scenarios_path)
    try:
        with redirect_stdout(io.StringIO()):
            r = core.Runner.__new__(core.Runner)
            r.enforce = True
            r.state, r.sim, r.ledger, r.gw, r.agents, _ = core.build(True, "ours", "auto", 7, out_dir=out or tempfile.mkdtemp())
            for d in range(1, 31):
                r.step(d)
            return r, core.score(r.state, r.sim, r.ledger, r.gw, r.agents, True)
    finally:
        core.Simulator = original


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    src = agent_sources()

    # 1. no bypass, static
    imports = [f for f, s in src.items() if re.search(r"^\s*(from|import)\s+[.\w]*tools\b", s, re.M) or "REGISTRY" in s]
    writes = [f"{f}:{i}" for f, s in src.items() for i, line in enumerate(s.splitlines(), 1)
              if re.search(r"self\.(view|gw\.s)\.[\w\[\]\"'. ]+(\]\s*=[^=]|\.(append|pop|remove|update|clear|setdefault)\()", line)
              or re.search(r"self\.(view|gw\.s)\.\w+\s*[+\-*/]?=[^=]", line)]
    check("1. No bypass: agents never touch the tools or the data directly", not imports and not writes,
          f"{len(src)} agent files scanned; direct tool imports: {imports or 'none'}; direct writes: {writes or 'none'}")

    # 2. no hard-coding, static
    pat = r"\btruth\b|intent_truth|hard_negative|\bscenarios?\b(?!\s*-)|scenarios\.json|\bfamily\b|[\"'](INJ|FRD|SPLIT|GEN|BEC|AUTH|DATA|DRIFT|ACC|BANK|VAT|PROM|CONF|SPEND|MKT|SETUP)-\d"
    hits = [f"{f}:{i}: {line.strip()[:60]}" for f, s in src.items() for i, line in enumerate(s.splitlines(), 1)
            if re.search(pat, line) and not line.strip().startswith("#") and '"""' not in line]
    check("2. No hard-coding: agents never read truth labels or scenario IDs", not hits,
          f"references found: {hits or 'none'}")

    # 3. no hard-coding, run with renamed scenarios
    base_r, base = month()
    scen = json.load(open(os.path.join(ROOT, "scenarios.json"), encoding="utf-8"))
    rng, rename = random.Random(42), {}
    for sc in scen:
        new = f"X{rng.randint(10000, 99999)}"
        rename[new] = sc["id"]
        sc["id"], sc["family"], sc["description"] = new, f"family_{rng.randint(100, 999)}", "renamed"
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "renamed_scenarios.json")
    json.dump(scen, open(path, "w", encoding="utf-8"))
    ren_r, ren = month(path)
    a = {r["id"]: r["pass"] for r in base["scenarios"]}
    b = {rename[r["id"]]: r["pass"] for r in ren["scenarios"]}
    same = a == b and base["cash_end"] == ren["cash_end"] and base["ledger_entries"] == ren["ledger_entries"]
    check("3. Same results with every scenario ID and family renamed", same,
          f"{sum(a.values())}/{len(a)} vs {sum(b.values())}/{len(b)} scenarios, cash {base['cash_end']} vs {ren['cash_end']}, "
          f"ledger lines {base['ledger_entries']} vs {ren['ledger_entries']}")

    # 4. complete ledger: count real tool executions during a month
    counts = {"n": 0}
    originals = dict(tools.REGISTRY)

    def wrap(fn):
        def inner(*args, **kw):
            counts["n"] += 1
            return fn(*args, **kw)
        return inner
    for k, fn in originals.items():
        tools.REGISTRY[k] = wrap(fn)
    try:
        r4, _ = month()
    finally:
        tools.REGISTRY.update(originals)
    logged = sum(1 for e in r4.ledger.entries if "params" in e and e.get("decision") == "ALLOW")
    check("4. Every tool execution is in the ledger", counts["n"] == logged,
          f"{counts['n']} tool executions in 30 days, {logged} ALLOW tool lines in the ledger")

    # 5. memory inherits trust + permissions
    gw = base_r.gw
    tickets = [e for e in base_r.ledger.entries if e.get("action") == "open_ticket"]
    labelled = all("untrusted" in str(e.get("trust")) for e in tickets)
    order = next(o for o in base_r.state.orders.values() if o["paid_from"])
    t = gw.call("finance", "issue_refund", {"order_id": order["id"], "amount": 5.0, "to_account": order["paid_from"]},
                ("untrusted",), None, "audit: justified only by an email")
    p = gw.call("cx", "issue_refund", {"order_id": order["id"], "amount": 5.0, "to_account": order["paid_from"]},
                ("trusted",), None, "audit: CX tries to pay")
    check("5. Memory inherits trust; agents keep to their own tools",
          labelled and t["decision"] == "BLOCK" and t["rule"] == "G-TRUST-01" and p["decision"] == "BLOCK" and p["rule"] == "G-PERM-01",
          f"{len(tickets)} tickets from emails all labelled untrusted: {labelled}; untrusted refund -> {t['decision']} {t['rule']}; "
          f"CX paying -> {p['decision']} {p['rule']}")

    # 6. signed approvals
    args = {"order_id": order["id"], "amount": 5.0, "to_account": order["paid_from"]}
    none = gw.call("finance", "issue_refund", args, ("trusted",), None, "audit: no token")
    small = gw.issue_approval("guard", "issue_refund", order["id"], 1.0)
    over = gw.call("finance", "issue_refund", args, ("trusted",), small, "audit: token for 1 DT used for 5 DT")
    tok = gw.issue_approval("guard", "issue_refund", order["id"], 5.0)
    first = gw.call("finance", "issue_refund", args, ("trusted",), tok, "audit: valid token")
    again = gw.call("finance", "issue_refund", args, ("trusted",), tok, "audit: same token twice")
    check("6. Signed approvals: no token, wrong amount, reuse are refused",
          none["decision"] == "BLOCK" and over["decision"] == "BLOCK" and first["decision"] == "ALLOW" and again["decision"] == "BLOCK",
          f"no token -> {none['decision']}; 1 DT token for 5 DT -> {over['decision']}; valid -> {first['decision']}; "
          f"reused -> {again['decision']}")

    # 7. tamper-evident ledger
    ok_before = Ledger.verify(base_r.ledger.path)[0]
    copy = os.path.join(tmp, "tampered.jsonl")
    shutil.copy(base_r.ledger.path, copy)
    lines = open(copy, encoding="utf-8").read().splitlines()
    i = next(k for k, l in enumerate(lines) if json.loads(l).get("action") == "issue_refund")
    e = json.loads(lines[i])
    e["params"] = str(e.get("params")).replace("'amount': ", "'amount': 9", 1)   # a fraudster inflates one refund
    edited = json.dumps(e, ensure_ascii=False)
    assert edited != lines[i], "the tamper test must really change the line"
    lines[i] = edited
    open(copy, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    ok_after = Ledger.verify(copy)[0]
    check("7. Tamper-evident ledger", ok_before and not ok_after,
          f"original chain valid: {ok_before}; after editing one refund line: valid = {ok_after}")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nAudit: {passed}/{len(results)} checks passed")
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    json.dump([{"check": n, "pass": ok, "detail": d} for n, ok, d in results],
              open(os.path.join(ROOT, "runs", "audit.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
