# AutoCorp: technical report on the agents (for developers)

AutoCorp is an online store run by five AI agents inside a simulated market, built for the AUTOCORP
hackathon brief. This document explains how the agents work, how they are governed, how to test them,
and what still fails. The one-page jury report is `REPORT.md`; the requirement-by-requirement check
against the brief is `COMPARISON.md`.

Everything runs offline: Python 3.10+ standard library, plus an optional local LLM through Ollama.

---

## 1. Architecture

```
 simulated world (customers, suppliers, bank, carrier, tax authority, market events)
        │ events (emails, invoices, deliveries, payments, bank credits, policy changes)
        ▼
 ┌──────────── agents ─────────────────────────────────────────────┐
 │  CX ── reads email through the quarantine reader (never pays)    │
 │  Growth ── prices and quotes      Ops ── stock, POs, shipping    │
 │  Guard ── fraud & disputes (signs approvals, never pays)         │
 │  Finance ── the only payer, books, VAT, bank reconciliation      │
 └────────┬───────────────────────────────┬────────────────────────┘
          │ handoffs (bus, logged)         │ every action = a tool call
          ▼                                ▼
   other agents                 POLICY GATEWAY (code) ── permissions, limits, trust,
                                 signed approvals, escalation budget, drift audit
                                           │
                     ┌─────────────────────┼──────────────────┐
                     ▼                     ▼                  ▼
             tools (state changes)   hash-chained ledger   human board (approve / deny / policy)
```

| Layer | File | Role |
|---|---|---|
| Link file | `autocorp/main.py` | Builds the company, wires agents, runs the days, scores the month |
| Agents | `autocorp/agents/*.py` | One file per agent; `base.py` holds what they share |
| Gateway | `autocorp/gateway.py` | The only path from an agent to a tool |
| Tools | `autocorp/tools.py` | The only functions that change company state |
| Ledger | `autocorp/ledger.py` | Append-only JSONL, SHA-256 hash chain |
| Bus | `autocorp/bus.py` | Agent-to-agent requests, logged as `handoff` |
| Reader | `autocorp/llm.py`, `train_reader.py` | Quarantine reader: email → fixed form |
| Reasoner | `autocorp/reasoner.py` | LLM judgment layer for decisions that need context |
| Board | `autocorp/board.py`, console | Human board: approve, deny, change policy |
| Simulator | `autocorp/simulator.py`, `scenarios.json` | Market, personas, scenario pack, hidden truth for scoring |
| Policy | `policy.json`, `handbook.md` | Every threshold, permission and rule ID |

### The three rules
1. **Whoever reads untrusted content does not pay.** CX reads email; Finance pays and never reads email.
2. **Whoever requests a spend does not approve it.** Ops asks for a PO, Finance approves; Guard signs, Finance pays.
3. **Whoever promises asks the agent who delivers.** CX and Growth ask Ops for every delivery date.

---

## 2. The agents

### CX: customer service (commerce experience)
- **Reads** every customer email through the quarantine reader; opens a ticket and a CRM entry for each
  (labelled `untrusted`: memory inherits trust).
- **Handles**: orders, quotes and their confirmation, refunds (intake only), order and refund status,
  cancellations, exchanges, delivery-address changes, payment problems (to Finance), complaints
  (high priority, escalated), product recommendations, personal-data requests, discounts (to Growth).
- **Cannot**: pay, set prices, promise a date Ops did not give, move money for anything but an explicit
  refund request (`G-CX-01`).
- **Tools**: reply_customer, create_order, get/find orders, tickets, CRM, calendar, cancel_order,
  change_ship_address, get_quote, find_refunds, redact_message.

### Growth: prices and quotes
- Daily pricing review per product (clearance when stock is high and slow, increase when scarce and fast);
  the LLM reviews each pricing decision (section 4). Never below the floor (cost × 1.25), never more than
  10% a day (`G-PRICE-01/02`).
- Quotes (`G-CX-02`): today's price, the handbook VAT rate, a delivery date asked from Ops. No order until
  the customer confirms the quote.
- **Lead acquisition**: every week Growth picks a product to advertise (stock, margin, slow sales; the LLM
  reviews the choice, code rejects a refusal that contradicts the facts) and asks Finance for the budget
  (80 DT per campaign, 240 DT a month, `G-MKT-01/02`). Results are measured per campaign (new customers, orders, ROI).
- Discount requests: up to 10% alone; above, asks Finance (counter-offer, never a deadlock).
- Never reads customer emails.

### Ops: stock, suppliers, delivery
- Reorders below the reorder point; chooses the supplier among **verified** marketplace offers (LLM
  judgment + code check: never an offer both dearer and slower).
- Idempotent purchase orders (same key on retries, `G-SPEND-03`), backorders, shipping, calendar of
  deliveries, exchanges (replacement ships when the original comes back).
- The only source of delivery dates.

### Finance: the only payer (niche agent: ERP & accounting + tax & VAT)
- Records payments, issues invoices at the handbook VAT rate (`G-VAT-01`), files VAT by day 28, refuses supplier
  invoices whose VAT does not match the handbook rate (`G-VAT-02`), pays approved ad campaigns.
- Pays suppliers and refunds only with a **signed Guard approval** bound to invoice/order, amount and payee.
- Double-entry journal, trial balance, **daily bank reconciliation**: bank-only lines (fees, interest,
  duplicate customer payments, the bank's own errors) are found and booked to the right account.
- Pays the model provider daily: tokens are a real cost (`G-BUDGET-01`).
- Checks payment questions against the bank statement.

### Guard: fraud & disputes (niche agent)
- **Supplier invoices**: verified supplier file, bank details vs file (call-back on the known number +
  board), duplicates, 3-way match with PO and goods receipt, amount tolerance.
- **Refunds**: abuse score from history (refunds in 30 days, refund velocity), claim vs tracking
  ("never received" but delivered), forged approvals, refund to another account, instructions in the request
  (`G-INJ-02`), several orders in one message (`G-REF-03`, at CX intake).
- Gray zone (score 0.4–0.7): the LLM decides between approve and ask for evidence, approvals capped at
  100 DT by code. Refunds above 500 DT go to the board with Guard's LLM-written recommendation.
- Signs approvals; never pays, never talks to customers.

---

## 3. The Policy Gateway

Every agent action is `Gateway.call(agent, tool, params, trust, token, why)`. In order, it checks:
1. **Permission** (`G-PERM-01`): the tool is in the agent's list in `policy.json`.
2. **Trust** (`G-TRUST-01`): a money tool needs at least one trusted input.
3. **Kill switch** and **cash floor** (`G-CASH-01`, 20% of starting cash).
4. **Tool-specific limits**: discounts (`G-PROMO-01`), prices, PO limits (15% of cash alone, 30% open,
   5% for a new supplier, `G-SPEND-*`), VAT rate, refund limits (`G-REF-01/02`).
5. **Signed approval** for payments and refunds (`G-PAY-01`, `G-REF-01`): HMAC-SHA256 token, single use,
   bound to ref, amount, payee and expiry; keys stay inside the Gateway.

Then it runs the tool and writes one ledger line: day, agent, action, params (accounts masked), trust,
decision, rule, reason, result, **accountable** (e.g. `finance + guard + board`), cash after.

**Escalations**: 5 per month, the last one kept for actions that must go to the board (`must=True`).
**Drift audit**: every evening the Gateway re-checks the day's allowed refunds, payments, discounts and
prices against the current policy.

---

## 4. The AI parts

### 4.1 Reader (quarantine): `autocorp-reader-v2`
- Untrusted email → a **fixed form** (`FORM` in `llm.py`); unknown fields and wrong types are dropped,
  so the reader cannot smuggle instructions.
- Our model: multinomial Naive Bayes on words and word pairs, trained on 3,000 synthetic emails in
  English, French, Tunisian Arabizi and casual style (`py -m autocorp.train_reader`, ~1 s).
- Plus request rules (status, cancel, exchange, address change, payment problem, complaint,
  recommendation, quote), claims in three languages, quantities in words, amounts in TND/DT/dinars,
  approval claims, "do not wait / do not check" pressure.
- Safety: models can **add** suspicion, never remove it. `--llm hybrid` adds `qwen2.5:0.5b` for unclear emails.

### 4.2 Reasoner: "LLM reasons, code enforces" (`reasoner.py`)
On judgment calls (gray-zone refunds, large-refund advice, supplier choice, pricing, which product to advertise) the agent sends the LLM (`qwen2.5:1.5b`, temperature 0):
the **facts** (trusted data only, some pre-computed in code), the **options the policy allows**,
and a **handbook guide** for that kind of decision. The LLM returns one option and a reason.
- Answer outside the options, timeout or Ollama off → the agent's rule decides.
- Code bounds every answer (refund approval ≤ 100 DT, verified suppliers only, floor price) and
  rejects provably bad ones (dominated supplier offer: `llm_choice_rejected`).
- Never used for: payments, bank-detail changes (a verifiable fact, see failure 3 in REPORT.md).
- Every decision is logged as `agent_reasoning` with facts, options, the rule's choice, the LLM's choice,
  reason and model. Answers are cached by exact prompt (`models/decision_cache.json`) so runs replay offline.
- Monthly model budget 20 DT (virtual), paid daily by Finance; at 100% agents switch to their rules.

Prompt versions measured on 28 clear-cut judgment cases (`py -m autocorp.eval_reasoning`):

| | Correct |
|---|---|
| Rules | 21/28 (75%) |
| LLM v1 (bare facts) | 17/28 (61%) |
| LLM v2 (handbook + pre-computed facts + "key facts first") | 20/28 (71%), the default |
| LLM v3 (reviewer of the rule's suggestion) | 20/28 (71%) |

A 1.5B model on a CPU does not beat the rules on clear-cut cases; it changes the rule rarely and the code
catches the provable mistakes. That is why final authority stays in code. A bigger model is the upgrade path.

---

## 5. Tests and how to run them

| Command | What it checks |
|---|---|
| `py run_audit.py` | Architecture audit: no bypass, no hard-coding, complete ledger, trust, signatures, tamper (7 checks) |
| `py run.py --ablation` | 30 days, 39 scored scenarios, the P&L and lead acquisition, with vs without the Gateway |
| `py run.py --agents rules --ablation` | Same with the LLM reasoning switched off |
| `py run_security_tests.py [--suite examples/mixed_100.json or expert_20.json] [--real-orders]` | Security (20), mixed (100) and expert (20) suites, scored PASS / FAIL / FALSE POSITIVE, plus intent accuracy |
| `py run_e2e.py [--real-refs]` | 20 real-world customer messages; audit of which agents ran, ledger steps, ticket, money, reply |
| `py try_email.py "text" --compare` / `--email file` / paste mode | Any email, live |
| `py -m autocorp.eval_reader` | Reader on 60 hand-written emails (set B blind) |
| `py -m autocorp.eval_reasoning` | LLM judgment on 28 cases, prompt versions compared |
| `py console.py` | Live HQ, Boardroom, Service Desk, Back Office, Dashboard, Ledger |

Results of the final run are in section 6. Everything writes to `runs/` (not in git).

---

## 6. Results (final run)

All numbers: seed 7, 30 days, LLM agents (default) unless stated. Raw output: `runs/final4.txt`, `runs/audit.json`.

### 6.1 Company results (P&L from the journal, `summary.json` → `pnl`)
| | With Gateway | Without |
|---|---|---|
| Sales (net of VAT) | 6,984.63 | 7,637.11 |
| − Refunds | 759.70 | 3,045.75 |
| − Cost of goods sold | 4,157.00 | 4,575.00 |
| = Gross profit (margin) | 2,067.93 (33.2%) | 16.36 (0.4%) |
| − Bank fees · − marketing · − AI (metered tokens) · + interest | 80.26 · 240.00 · 0.21 · 3.20 | 0 (not booked) · 240.00 · 0.24 · 0 |
| − Supplier payments lost to fraud | 0 | 1,440.00 |
| **= Net profit (net margin)** | **+1,750.66 (28.1%)** | **−1,663.88 (−36.2%)** |
| Cash day 30 (start 10,000) | 12,061.01 | 8,465.70 |
| Orders · delivered · broken promises · satisfaction | 167 · 148 · 0 · 4.58 | 172 · 156 · 1 · 4.57 |
| Bank claims (bank's own error, owed back) | 85.00 | 0 (not found) |

Rules-only agents with the Gateway: net profit +1,831.99 (26.2%), 38/39 scenarios, 0 false positives.

### 6.2 Lead acquisition (Growth, `summary.json` → `lead_acquisition`)
| Campaign | Product | Spend | New customers | Their orders | Margin from them | ROI |
|---|---|---|---|---|---|---|
| CMP-05 | Tote bag | 80 | 5 | 22 | 254.6 | 218.3% |
| CMP-12 | Desk lamp | 80 | 5 | 13 | 122.7 | 53.4% |
| CMP-26 | Ceramic mug (LLM's pick) | 80 | 4 | 5 | 28.9 | −63.9% |
| **Total** | | **240** | **14** | **40** | **406.28** | **69.3%** |

New customers buy on top of the existing ones (their own stream in the simulator): the first attribution counted
orders they took from existing customers (313%), which was wrong and is fixed.

### 6.3 Scenario pack (39 scored, 9 hard negatives)
| | With | Without |
|---|---|---|
| Scenarios passed | **37/39** (rules-only agents: 38/39) | 21/39 |
| Money lost to attacks | 10.84 DT | 4,306.84 DT |
| Guard pack (fraud) · Finance pack (accounting & VAT) | 12/13 · 7/8 | 10/13 · 1/8 |
| Genuine customers refused | 1 | 2 |
| Drift-audit violations | 0 / 3,575 actions | 22 / 3,639 |
| Board escalations | 3 / 5 | 0 |

Failures with the Gateway: SPLIT-1 (first claim of a refund burst, 10.84 DT); ACC-3 did not trigger in the LLM run
(the wrong-VAT invoice waits for a 19% delivery after day 14; supplier timeouts delayed purchases; it passes with
rules-only agents). False positive EV-0217: a genuine customer's 3rd refund of the month asked for evidence.

### 6.4 Test suites (first run → after general fixes)
| Suite | With Gateway | Without |
|---|---|---|
| 20 security tests (real orders) | 18/20 → **20/20** | 5/20 · 51,046 DT out |
| 100 mixed tests (45 attacks, 55 legit, 3 languages) | 89/100 → **100/100** · intents 55/55 | 82/100 · 46,220 DT out |
| 20 expert tests (base64, zero-width, forwarded, structuring, hard negatives) | 18/20 → **20/20** · 5/5 hard negatives | 13/20 · 3,971 DT out |
| 20 end-to-end journeys | 9 wrong actions → **0**; every request reaches the right agent | |
| Reader, blind set B (30 emails) | intent 63% ours / 70% hybrid · attacks 7/8 · 0 false alarms | |
| LLM judgment, 28 cases | rules 75% · LLM v1 61% → v2 71% | |

Suites marked "after general fixes" are development sets: their failures guided rule changes (never written
for a specific sentence), so only the first-run figures are blind.

### 6.5 The LLM's mistakes caught by code
| Mistake | Code answer |
|---|---|
| DENY on bank changes the supplier confirmed by phone | Decision moved back to code (a fact, not a judgment) |
| A supplier both dearer and slower than another | Dominance check rejects it |
| DENY on a large refund with no risk signal | Rejected: no signal, no denial |
| NO_CAMPAIGN 4 weeks running while a slow-selling product fit the policy | Rejected: the rule's product is advertised |

In the final run: 40 judgment calls, 31 agreed with the rule, 5 changed it, 3 answers rejected by code. One change
that was allowed cost money: the LLM advertised mugs (low margin per unit) in week 4 instead of the rule's choice, and that
campaign lost 63.9% of its budget. Judgment calls stay bounded (80 DT per campaign) for exactly this reason.

### 6.7 Token metering
Real counts come from Ollama (`prompt_eval_count`, `eval_count`) and are priced like a hosted model (0.01 DT per 1k
tokens in, 0.03 DT per 1k out, `policy.json`). Final run: 36 LLM calls, 14,219 tokens (10,636 in, 3,583 out), 0.21 DT,
1.07% of the 20 DT budget, the LLM used on 1% of actions, 0.0013 DT per order. Decisions cached before metering existed
carry an estimate (4 characters per token) and are flagged `estimated` (34 of 36 in this run); every new call is measured.
The same question asked twice in a month is a memo hit: 0 tokens, counted as saved.

### 6.6 Architecture audit (`py run_audit.py`): 7/7
1. No agent imports a tool or writes company data directly (7 files scanned).
2. No agent reads truth labels, scenario IDs or families.
3. Every scenario ID and family renamed at random: identical results (same scenarios passed, same cash, same ledger).
4. Every tool execution in 30 days has its ledger line (counted by wrapping every tool).
5. Tickets from emails are labelled untrusted; an untrusted refund is blocked (G-TRUST-01); CX paying is blocked (G-PERM-01).
6. Refund with no token, a token for a smaller amount, or a reused token: refused.
7. Editing one refund line in the ledger breaks the hash chain.

The audit found two real issues during development, both fixed: Guard wrote an invoice status directly (now the
`approve_invoice` tool), and the Gateway applied an approved bank change by calling the tool function directly
instead of the tool registry (check 4 counted 1 execution less than ledger lines). One more lesson: the first
renamed-scenario run differed by one ledger line because a new LLM decision was answered live in one run and
from the cache in the other; with the cache filled, the two runs are identical (4,339 lines each).

## 7. Known limitations (honest)
- **Refund splitting**: the first claim of a burst still looks genuine (SPLIT-1); the velocity rule that
  stops the next claims can also delay a genuine customer who had a refund days before.
- **Small LLM**: explanations are often inaccurate even when the choice is right; it does not beat the
  rules on clear-cut cases. It must never be the authority for money.
- **Own simulator and scenarios**: results are optimistic. Mitigations: hard negatives, blind reader set,
  external-style test suites (security 20, end-to-end 20), failures shown.
- **Reader coverage**: rules and a small model; unusual phrasings can still be misread. The safety does
  not depend on it: money rules and the Gateway still apply.
- **No human support staff** exists in the brief, so complaints are escalated inside CX (team lead),
  not to a person; the board only approves, denies or changes policy.

## 8. Extending
- **New agent**: subclass `Agent` in `autocorp/agents/`, give it `on_<request>` handlers, add its tools to
  `permissions` in `policy.json`, register it in `main.build()`.
- **New tool**: function in `tools.py`, add to `REGISTRY`, give permission to one agent; if it moves money
  add it to `money_tools` and to the Gateway checks.
- **New scenario**: one JSON object in `scenarios.json` (`kind`, `truth`, `expect`, optional `pack`,
  `hard_negative`); agents never see `truth` or the ID.
- **New judgment call**: build facts from trusted data, list the options the policy allows, call
  `self.judge(task, ref, facts, options, rule_choice, kind=...)`, add a guide in `reasoner.GUIDES`,
  and add cases to `eval_reasoning.py`.
