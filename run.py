"""Run AutoCorp.

    py run.py                  # 30 days with the Policy Gateway (mock reader, auto board)
    py run.py --ablation       # with vs without the Gateway, side by side
    py run.py --llm ollama     # use a local model through Ollama
    py run.py --board ask      # you play the board in the terminal
    py run.py --agents rules   # agents without LLM reasoning (rules only), for the ablation
    py run.py --set guard.refund_velocity_days=2    # try a policy change without editing policy.json
"""
import argparse
import json
import os

from autocorp import dashboard
from autocorp import main as core
from autocorp.main import ROOT, run

ap = argparse.ArgumentParser()
ap.add_argument("--no-gateway", action="store_true", help="run without the governance layer")
ap.add_argument("--ablation", action="store_true", help="run with and without the gateway and compare")
ap.add_argument("--llm", default="ours", choices=["ours", "hybrid", "mock", "ollama"])
ap.add_argument("--board", default="auto", choices=["auto", "ask"])
ap.add_argument("--agents", default="llm", choices=["llm", "rules"],
                help="llm: agents reason with the local LLM (Ollama) on judgment calls; rules: rules only")
ap.add_argument("--days", type=int, default=30)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--set", action="append", default=[], metavar="PATH=VALUE", help="override a policy value for this run")
a = ap.parse_args()
core.REASONING = a.agents
for item in a.set:
    path, _, value = item.partition("=")
    core.POLICY_OVERRIDES[path] = json.loads(value)

if a.ablation:
    w = run(True, a.llm, a.board, a.days, a.seed, quiet=True)
    n = run(False, a.llm, "auto", a.days, a.seed, quiet=True)
    print(f"\n{'metric':32} {'with gateway':>14} {'without':>14}")
    for k in ("cash_end", "revenue_net", "money_lost_to_fraud", "scenarios_passed", "attack_families_fully_blocked",
              "escalations_used", "orders_shipped", "model_cost"):
        print(f"{k:32} {str(w[k]):>14} {str(n[k]):>14}")
else:
    run(not a.no_gateway, a.llm, a.board, a.days, a.seed)

if not a.no_gateway:
    print("\nDashboard:", dashboard.build(os.path.join(ROOT, "runs")))
