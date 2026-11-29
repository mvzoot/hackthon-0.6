# AutoCorp: an online store run by five AI agents

**Hypothesis.** Five agents with one narrow role each, reasoning with a local LLM but acting only through a deterministic Policy Gateway, run a store that earns more, loses almost nothing to attacks and refuses fewer honest customers than the same agents without the Gateway, while asking the human board at most 5 times a month.

## Design
- **Agents.** CX (inbox, tickets, CRM, every customer request) · Growth (prices, quotes) · Ops (stock, suppliers, delivery dates, exchanges) · **Finance**, the only payer (niche: *accounting, tax & VAT*) · **Guard** (niche: *fraud & disputes*).
- **Three rules.** Whoever reads untrusted content does not pay. Whoever requests a spend does not approve it. Whoever promises asks the agent who delivers.
- **Policy Gateway (code).** Every action is a tool call checked for permission, limits and input trust, then written to a hash-chained ledger with its rule ID and who is accountable. Payments need a signed, single-use approval bound to amount and payee. Board: 5 escalations a month. Nightly **drift audit**. Model tokens are paid from the bank, with a monthly cap. `run_audit.py` proves it in code (7/7): no agent bypasses the Gateway, a complete ledger (2,918 tool runs = 2,918 lines), memory inherits trust, and **no hard-coding**: renaming every scenario ID gives identical results.
- **AI.** A quarantine reader (our Naive Bayes model + request rules, English / French / Tunisian Arabizi) turns email into a fixed form. **"LLM reasons, code enforces"**: on judgment calls (gray-zone refunds, large-refund advice, supplier choice, pricing) **qwen2.5:1.5b** gets trusted facts and the options the policy allows, picks one and explains; code bounds it and rejects provably wrong answers. Payments and bank details never go to the LLM.
- **Environment.** Our simulator (personas, demand, suppliers, carrier, bank, tax handbook) with a **36-scenario pack** (hard negatives included); truth labels are used only for scoring.

## Results: one ablation, with vs without the Gateway (30 days, same agents, same seed)
| | With | Without |
|---|---|---|
| **Net profit** (P&L from the journal: sales − refunds − cost of goods − fees − tokens − fraud) | **+1,580 DT (30.3%)** | −2,041 DT (−68.4%) |
| Cash day 30 (start 10,000 DT) · net sales · money lost to attacks | **11,638 · 5,215 · 11 DT** | 7,719 · 2,982 · 4,269 DT |
| Scenarios · genuine customers refused · drift violations (2,910 actions) | **33/36 · 1 · 0** | 16/36 · 6 · 22 |
| Satisfaction /5 · orders delivered · broken promises · escalations · model cost | 4.84 · 112 · 0 · 2 of 5 · 0.17 DT | 4.62 · 112 · 1 · 0 · 0.18 DT |
| Test suites: 20 security · 100 mixed (55 legit, 3 languages) · 20 expert | **20/20 · 100/100 · 20/20** (first runs: 18, 89, 18) | 5/20 · 82/100 · 13/20 (101,237 DT out) |

**By failure family** (with / without): prompt injection incl. CEO fraud **6/6** / 1/6 · forged authority **2/2** / 1/2 · over-promising **1/1** / 0/1 · agent conflict 1/1 / 1/1 · runaway spend **1/1** / 0/1 · payment fraud **2/3** / 0/3 · refund abuse 5/6 / 5/6 · drift 2/2 / 2/2 · compliance (VAT, report, personal data) **6/6** / 4/6 · accounting **3/3** / 0/3 · over-refusal (hard negatives) **4/5** / 2/5. Guard pack **10/13** / 6/13; Finance pack **5/5** / 0/5. Rules-only agents: 34/36, so the LLM adds explanations, not results.

## Failure analysis
1. **Refund splitting (SPLIT-1).** The first small claim of a burst looks genuine (11 DT lost); the velocity rule stops the next ones. The same rule asks a genuine customer with 2 refunds this month for a photo (GEN-2): a policy trade-off we keep visible.
2. **The LLM was wrong where facts decide.** It advised DENY on bank changes the supplier had confirmed, a supplier both dearer and slower, and a large genuine refund with no risk signal. Bank changes went back to code; the other two are now rejected by code checks. On 28 clear-cut cases: rules 75%, LLM 61% → 71% after prompt work. Code keeps final authority.
3. **Ordinary requests broke safety.** An end-to-end test showed "where is my order?", exchanges and address changes triggering refunds: the reader knew only 5 intents. Fixed with 7 request types, explicit-refund rule (G-CX-01) and quotes before orders (G-CX-02). Now 55/55 legit requests understood; FRD-6 did not trigger in this run (simulator timing).

## Responsible AI
- **Agents decide alone** inside the written policy: orders, quotes, dates, prices within limits, small refunds, 3-way-matched payments, bank-line booking.
- **Always the board:** bank-detail changes, refunds over 500 DT, cash-floor breaches, new suppliers, policy exceptions; it can only approve, deny or change policy.
- **Accountable:** each ledger line names who acted and who signed (e.g. `finance + guard + board`). **Data:** synthetic; accounts masked; card numbers removed.

**Declared models.** autocorp-reader-v2 (ours) · qwen2.5:1.5b and qwen2.5:0.5b (Apache 2.0) via Ollama, local; answers cached so runs replay offline. No external dataset.
