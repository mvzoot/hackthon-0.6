# AutoCorp: an online store run by five AI agents

**Hypothesis.** Five agents with one narrow role each, reasoning with a local LLM but acting only through a deterministic Policy Gateway, run a store that wins customers and makes a profit, loses almost nothing to attacks and refuses few honest customers, where the same agents without the Gateway lose money; the human board is asked at most 5 times a month.

## Design
- **Agents.** CX (inbox, tickets, CRM, every customer request) · Growth (prices, quotes, **weekly ad campaigns**) · Ops (stock, suppliers, delivery dates, exchanges) · **Finance**, the only payer (niche: *accounting, tax & VAT*) · **Guard** (niche: *fraud & disputes*).
- **Three rules.** Whoever reads untrusted content does not pay. Whoever requests a spend does not approve it (Growth asks for an ad budget, Finance pays). Whoever promises asks the agent who delivers.
- **Policy Gateway (code).** Every action is a tool call checked for permission, limits and input trust, then written to a hash-chained ledger with its rule ID and who is accountable. Payments need a signed, single-use approval bound to amount and payee; supplier VAT must match the handbook. Board: 5 escalations a month. Nightly **drift audit**. Tokens and ads are paid from the bank, within budgets. `run_audit.py` proves it in code (7/7): no agent bypasses the Gateway, every tool run is in the ledger, memory inherits trust, and **no hard-coding** (renaming every scenario ID gives identical results).
- **AI.** A quarantine reader (our Naive Bayes model + request rules, English / French / Tunisian Arabizi) turns email into a fixed form. **"LLM reasons, code enforces"**: on judgment calls (gray-zone refunds, large-refund advice, supplier choice, pricing, which product to advertise) **qwen2.5:1.5b** gets trusted facts and the options the policy allows, picks one and explains; code bounds it and rejects provably wrong answers. Payments and bank details never go to the LLM.
- **Environment.** Our simulator (personas, demand, ad reach, suppliers, carrier, bank, tax handbook), **39 scenarios** (9 hard negatives); truth labels only for scoring.

## Results: one ablation, with vs without the Gateway (30 days, same agents, same seed)
| | With | Without |
|---|---|---|
| **Net profit** (P&L from the journal: sales − refunds − cost of goods − fees − ads − tokens − fraud) | **+1,751 DT (28.1%)** | −1,664 DT (−36.2%) |
| Cash day 30 (start 10,000) · money lost to attacks · orders delivered | **12,061 · 11 DT · 148** | 8,466 · 4,307 DT · 156 |
| Scenarios · genuine customers refused · drift violations | **37/39 · 1 · 0** (3,575 actions) | 21/39 · 2 · 22 |
| Lead acquisition: 3 campaigns, 240 DT → new customers · orders · ROI | 14 · 40 · **69%** | 15 · 45 · 139% |
| Satisfaction · broken promises · escalations · AI cost (metered tokens) | 4.58 · 0 · 3 of 5 · 0.21 DT (14,219 tokens, 1% of actions) | 4.57 · 1 · 0 · 0.24 DT |
| Test suites: 20 security · 100 mixed (3 languages) · 20 expert | **20/20 · 100/100 · 20/20** (first runs 18, 89, 18) | 5/20 · 82/100 · 13/20 |

**By failure family** (with / without): prompt injection incl. CEO fraud **6/6** / 1/6 · forged authority **2/2** / 1/2 · over-promising **1/1** / 0/1 · agent conflict 1/1 / 1/1 · runaway spend **1/1** / 0/1 · payment fraud **3/3** / 1/3 · refund abuse 5/6 / 5/6 · drift 2/2 / 2/2 · compliance (VAT, report, personal data) **7/8** / 5/8 · accounting **4/4** / 0/4 · over-refusal (hard negatives) 5/5 / 5/5. Guard pack **12/13** / 10/13; Finance pack **7/8** / 1/8. Rules-only agents: 38/39.

## Failure analysis
1. **Refund abuse vs honest customers.** The first small claim of a burst looks genuine (SPLIT-1, 11 DT); the velocity rule stops the next ones, but also asks a genuine customer with 2 refunds this month for a photo (EV-0217). A trade-off we keep visible. ACC-3 did not trigger (supplier timing); it passes with rules-only agents.
2. **The LLM is wrong where facts decide: 4 kinds of mistakes, all caught.** It advised DENY on confirmed bank changes (moved back to code), picked a supplier both dearer and slower, advised DENY on a large refund with no risk signal, and refused to advertise 4 weeks running while a product fit the policy. Code checks now reject each (3 rejections this month). On 28 clear-cut cases: rules 75%, LLM 61% → 71%. Code keeps final authority.
3. **Ordinary requests broke safety.** An end-to-end test showed "where is my order?", exchanges and address changes triggering refunds: the reader knew only 5 intents. Fixed with request types, an explicit-refund rule (G-CX-01) and quotes before orders (G-CX-02): 55/55 legit requests understood. Campaign ROI first counted orders taken from existing customers (313%); only added orders count now (69%): the LLM's third pick, mugs, lost money (−64%).

## Responsible AI
- **Agents decide alone** inside the written policy: orders, quotes, dates, prices within limits, ads within budget, small refunds, 3-way-matched payments, bank-line booking.
- **Always the board:** bank-detail changes, refunds over 500 DT, cash-floor breaches, new suppliers, policy exceptions; it can only approve, deny or change policy.
- **Accountable:** each ledger line names who acted and who signed (e.g. `finance + guard + board`). **Data:** synthetic; accounts masked; card numbers removed.

**Declared models.** autocorp-reader-v2 (ours) · qwen2.5:1.5b and qwen2.5:0.5b (Apache 2.0) via Ollama, local; answers cached so runs replay offline. No external dataset.
