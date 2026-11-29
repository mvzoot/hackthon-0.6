"""Start the Board Console: watch the company live, approve or deny escalations, change policy.

    py console.py                 # opens http://127.0.0.1:8800 in your browser
    py console.py --delay 0.3     # faster days (seconds per simulated day)
    py console.py --timeout 60    # seconds before an unanswered escalation takes its default (DENY)
    py console.py --lan           # also reachable from a phone on the same Wi-Fi (prints a link with a key)
"""
import argparse

from autocorp.console import serve

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8800)
ap.add_argument("--llm", default="ours", choices=["ours", "hybrid", "mock", "ollama"])
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--days", type=int, default=30)
ap.add_argument("--delay", type=float, default=1.0, help="seconds per simulated day")
ap.add_argument("--timeout", type=int, default=180, help="seconds to answer an escalation")
ap.add_argument("--no-browser", action="store_true")
ap.add_argument("--lan", action="store_true", help="also open it to phones on the same Wi-Fi (with an access key)")
a = ap.parse_args()
serve(a.port, a.llm, a.seed, a.days, a.delay, a.timeout, not a.no_browser, a.lan)
