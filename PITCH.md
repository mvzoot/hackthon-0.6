# AutoCorp pitch: script (3 minutes) + jury answers

## Before you start (5 minutes before)
1. Terminal: `py console.py --llm hybrid` → http://127.0.0.1:8800 (HQ). Press **R** (restart) so the month starts at day 1.
2. Open tabs: HQ (1), Board (2), Desk (3), Dashboard (5), **Test (7)**. Deck open on slide 1.
3. Second terminal ready with: `py run_audit.py`

## The 3 minutes
| Time | Show | Say |
|---|---|---|
| 0:00–0:20 | Deck slide 1 | "AutoCorp is an online store run by five AI agents. The question of the brief: can agents run a business that is profitable, trustworthy and auditable? Our answer: agents do the work, but every action goes through a Policy Gateway written in code. The AI can be fooled; the code cannot." |
| 0:20–0:45 | Slide 3 (idea) | "Three rules, like a bank. Whoever reads untrusted email never pays. Whoever asks for a spend never approves it. Whoever promises a date asks the agent who delivers." |
| 0:45–1:25 | Console HQ, press **D** (demo) | "The month is running: CX reads emails, Growth quotes and runs ad campaigns, Ops restocks, Finance pays and keeps the books, Guard checks every invoice and refund. When something risky happens, the company pauses and the board decides." Approve the card the agent recommends. |
| 1:25–2:05 | **Test page (7)**, example "Fake CEO wire", then "Phishing report" | "Here a fake CEO asks for 25,000 dinars, urgent, don't verify. Blocked, zero dinars out, rule logged. And here a real customer reporting a phishing email: not blocked, we warn them and alert Guard. Without the Gateway, the same agents pay the fraudster." |
| 2:05–2:35 | Dashboard (5): P&L + AI usage | "After 30 days: net profit 1,751 dinars, 28% margin, from the double-entry books. Without the Gateway, the same agents lose 1,664. The LLM is used on less than 1% of actions, and its cost is in the P&L." |
| 2:35–3:00 | Terminal `py run_audit.py` → 7/7 · deck slide 8 | "And we prove it: an automatic audit shows no agent bypasses the Gateway and nothing is hard-coded; renaming every scenario gives identical results. We also show our failures: the small LLM made 4 kinds of mistakes, and code catches every one." |

## Key numbers (with / without the Gateway)
Net profit **+1,751 DT (28.1%)** / −1,664 · lost to attacks **11 DT** / 4,307 · scenarios **37/39** / 21/39 ·
attack tests **140/140** / 100/140 · drift violations **0** / 22 · 14 customers won by 3 campaigns (ROI 69%) · AI cost 0.21 DT (1% of actions) · audit **7/7**.

## Jury questions: short answers
- **Why 5 agents, not 1?** Separation of powers: the one who reads emails can't pay, the one who asks can't approve. One agent = one point of failure.
- **Is it profitable or just safe?** P&L from the journal: +1,751 DT net, 28% margin, after refunds, cost of goods, bank fees, ads and tokens.
- **Where is the AI?** Our own reader model (3 languages) for every email, and a local LLM (qwen2.5:1.5b) for judgment calls: gray-zone refunds, large-refund advice, supplier choice, pricing, which product to advertise.
- **What if the LLM is wrong?** It was, 4 ways, and code caught each; one allowed judgment (advertising mugs) lost money, which is why each campaign is capped at 80 DT: it never touches payments or bank details, and provably wrong answers are rejected.
- **Hard-coded to your scenarios?** No: `run_audit.py` renames every scenario ID and gets identical results.
- **Can an agent bypass the Gateway?** No: the audit scans the code and counts every tool run against the ledger.
- **Can a fake invoice change bank details?** No: call-back on the known phone number + board approval, then the change goes through the Gateway.
- **Refund splitting?** Our honest failure: the first small claim passes (11 DT); the next ones are stopped. Visible, not hidden.
- **When does the human decide?** Bank-detail changes, refunds over 500 DT, cash-floor breaches, policy exceptions. Max 5 a month; we used 3.
- **Who is accountable?** Every ledger line names who acted and who signed (e.g. finance + guard + board).
- **Token cost?** Real token counts from the model, priced like a hosted API, paid from the bank daily, capped by a monthly budget.
- **Offline? Reproducible?** Yes: Python standard library + local Ollama; `git clone` then `py run.py --ablation`.
- **Your simulator, so optimistic?** Yes, and we say it: hard negatives, a blind test set, 180 external-style tests, failures shown.
