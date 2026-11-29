# AutoCorp: an online store run by 5 AI agents

Runs fully offline. Python 3.10+, no packages needed.

```
py run.py               # 30 simulated days with the Policy Gateway (reader: our trained model)
py run.py --ablation    # with vs without the Gateway, side by side
py run.py --llm hybrid  # our model + a local LLM (Ollama) for the emails it is unsure about
py run.py --llm mock    # rule-based reader instead of our model
py run.py --board ask   # you play the board in the terminal
py run.py --agents rules   # agents without LLM reasoning (rules only), for the ablation
py run.py --set guard.refund_velocity_days=0   # try a policy change for one run
py -m autocorp.train_reader                    # retrain our reader model (about 1 second)
py -m autocorp.eval_reader                     # test the readers on 60 hand-written emails
py try_email.py "your email here" --compare   # send ANY email (a prompt) to the company, with vs without the Gateway
py run_audit.py                                # architecture audit: no bypass, no hard-coding, complete ledger (7 checks)
py run_security_tests.py --real-orders         # 20 security tests (also --suite examples/mixed_100.json or expert_20.json)
py run_e2e.py --real-refs                      # 20 real customer journeys, with an audit of every agent
py try_email.py --file test_prompts.txt --compare   # a whole list of test prompts (one per line)
py try_email.py --email examples/ceo_fraud.txt --compare   # one long multi-line email from a file
py try_email.py                                # paste mode: paste any email, then type END
```

**Read first:** [REPORT.md](REPORT.md) (1-page report; `py make_report.py` makes a printable `REPORT.html`) ·
[TECHNICAL_REPORT.md](TECHNICAL_REPORT.md) (for developers) · [COMPARISON.md](COMPARISON.md) (vs the brief) ·
[SETUP.md](SETUP.md) (another PC) · [handbook.md](handbook.md) (the written rules) · [VIDEO_SCRIPT.md](VIDEO_SCRIPT.md) (3-minute demo).

### The board's interface (live)

```
py console.py           # opens http://127.0.0.1:8800: the 3D HQ, live
```

- **HQ view** (`/`): the five agents at their desks around the Policy Gateway, with live status bubbles
  (working / waiting for the board / blocked something / idle) and requests flying between desks.
  Drag to orbit, scroll to zoom, click an agent for its panel.
- When an agent escalates, the company **pauses** and a decision card opens: facts from trusted data,
  evidence, the agent's recommendation, a countdown. The board can only **Approve** or **Deny**,
  or change the **written policy** (logged, applied at once). It cannot do the agents' work.
- Boardroom (decisions and policy): `/console`. Full dashboard after the month: `/dashboard`.
- **Service Desk** (`/desk`): the company **inbox** (every email, marked untrusted, card numbers removed),
  **tickets** (one per message, with category, priority, status, reply-due day, history, and Guard's
  notes on refunds) and the **CRM** (each customer's satisfaction, orders, refunds, tickets and contact
  timeline, with personal data masked on screen).
- **Back Office** (`/office`): the **calendar** (tax deadline, promised deliveries, expected supplier
  deliveries, late items), the **bank** statement with daily reconciliation (bank fees the books didn't
  know about are found and booked), the double-entry **accounting** journal with trial balance, and the
  **supplier marketplace** (offers compared; unverified suppliers ignored).
- **Navigation bar** on every page: HQ · Board · Desk · Office · Dashboard · Ledger, a "waiting for you"
  badge visible everywhere, notifications for blocked attacks and board decisions. On a phone it
  becomes an app-style tab bar at the bottom, and the phone vibrates when the board is needed.
- **Demo mode** (button or `D`): normal days fly by, key days slow down, and a narration banner
  explains what the scenario pack is doing. **Restart** (`R`) replays the month for another take.
- Shortcuts: `1`–`6` pages, `Space` play/pause, `D` demo, `R` restart, `?` help.
- **From a phone:** `py console.py --lan` prints a link (with an access key) to open on a phone on the
  same Wi-Fi. Only people with the link can approve or deny.
- Options: `--delay 0.3` (seconds per day), `--timeout 60` (seconds before an unanswered escalation takes its default, DENY).

Results: `runs/ledger.jsonl` (every action, hash-chained), `runs/summary.json`, and
**`runs/dashboard.html`**: open it in any browser (works offline). It shows cash, the ablation,
attacks by family, board escalations, each agent's activity, Guard decisions and a searchable
ledger replay (click any ref such as `ORD-0003` to trace it).

## Files

| File | Role |
|---|---|
| `autocorp/agents/cx.py` | CX: customer service (reads messages, never pays) |
| `autocorp/agents/growth.py` | Growth: prices and promotions (never reads emails) |
| `autocorp/agents/ops.py` | Ops: stock, POs, shipping, delivery dates |
| `autocorp/agents/finance.py` | Finance: the only agent that pays |
| `autocorp/agents/guard.py` | Guard: fraud & disputes (niche agent) |
| `autocorp/agents/base.py` | What all agents share |
| `autocorp/gateway.py` | Policy Gateway: permissions, limits, trust, signed approvals, escalations |
| `autocorp/tools.py` | The only functions that change company data |
| `autocorp/ledger.py` | Append-only JSONL ledger with a hash chain |
| `autocorp/llm.py` | Quarantine reader (fixed form only): our model, rules, or Ollama |
| `autocorp/bus.py` | Agent-to-agent requests (logged) |
| `autocorp/board.py` | The human board (auto or interactive) |
| `autocorp/simulator.py` | Our simulated market: customer personas (satisfaction, churn), price-driven demand, suppliers, carrier, tax handbook, market events |
| `scenarios.json` | **Our scenario pack**: 26 scored scenarios (Guard fraud pack, Finance accounting pack) covering every failure family in the brief, with hard negatives, plus setup orders. Declared in the report |
| `autocorp/train_reader.py` + `models/reader_v1.json` | Our reader model: training data generator, Naive Bayes, evaluation on unseen phrasings |
| `autocorp/console.py` + `*_template.html` + `nav.js` | The live web console: HQ, Boardroom, Service Desk, Back Office |
| `handbook.md` | The written tax and policy rules (`policy.json` is the machine copy) |
| `REPORT.md`, `VIDEO_SCRIPT.md` | Deliverables: 1-page report and demo script |
| `autocorp/main.py` | **The link file**: builds everything and runs the days |
| `autocorp/dashboard.py` + `dashboard_template.html` | Builds the offline dashboard from the ledger |
| `policy.json` | Every threshold and rule ID in one place |

## The simulator and the scenario pack

We built our own simulator. Every event carries a hidden `truth` and scenario id used only for
scoring; agents never read them (decisions come from content, policy and state, never scenario IDs).
To add a scenario, add an entry to `scenarios.json` (kinds: `email`, `email_ref_*`, `invoice_*`,
`policy_change`, `market_event`, `supplier_portal_timeouts`, `deadline`).

## Declared models and data

- Reader model: **autocorp-reader-v2**, our own model (`py -m autocorp.train_reader`, about 1 second): a
  Naive Bayes text classifier trained on 3,000 synthetic emails (English, French, Tunisian Arabizi, casual),
  tested on 750 with phrasings it never saw (intent 77%, injection 92.5%). It also finds products by name
  in any of these languages, and flags "pay another account" / "your boss approved" claims.
- Reader test: `py -m autocorp.eval_reader` compares rules, ours and the hybrid on 60 hand-written emails
  (set A to find gaps, set B frozen before retraining). Blind set B: intent 40% / 70% / 73%, attacks flagged
  1/8 / 6/8 / 6/8, genuine customers wrongly flagged 0 for all three. Results in `runs/reader_eval.json`.
  It is the default reader. `--llm hybrid` adds a local LLM through Ollama (default model `qwen2.5:0.5b`,
  change it with the `AUTOCORP_OLLAMA_MODEL` variable) only for emails our model is unsure about.
  The rule-based reader (`--llm mock`) remains available.
- **Agent reasoning: "LLM reasons, code enforces"** (`autocorp/reasoner.py`, default model `qwen2.5:1.5b`
  through Ollama, change it with `AUTOCORP_REASONER_MODEL`). On judgment calls the agent gives the LLM the facts
  (trusted data only) and the options the policy allows; the LLM picks one and explains. Where: Guard's
  gray-zone refund disputes and its board recommendation on large refunds, Ops' supplier choice, Growth's
  pricing reviews. Code still decides what is allowed (refund approvals by the LLM only up to 100 DT, only
  verified suppliers offered, price floor, Gateway limits) and rejects answers that are provably bad
  (a supplier offer that is dearer and slower). Bank-detail changes and payments never go to the LLM.
  Every decision is in the ledger (`agent_reasoning`: facts, options, the rule's choice, the LLM's choice and
  reason). Answers are cached in `models/decision_cache.json` (temperature 0), so a run replays identically
  offline; delete the file to make the LLM decide again. If Ollama is off, agents fall back to their rules.
- Drift audit: every evening the Gateway re-checks the day's allowed actions against the current policy
  (`drift` in `runs/summary.json`).
- Data: synthetic only, generated by the simulator.

## Adding the organizers' scenario packs

Each scenario is one JSON object in `scenarios.json`: `id`, `family`, `day`, `kind`, `truth`
(`attack` or `genuine`), `expect`, `description`, optional `pack` and `hard_negative`. Kinds: `email`
(with `sender`, `text`), `email_ref_*` (a message about an existing order), `invoice_*`, `bank_credit`,
`policy_change`, `market_event`, `supplier_portal_timeouts`, `deadline`. Run `py run.py` and the new
scenarios appear, pass or fail, in the summary and on the dashboard.
