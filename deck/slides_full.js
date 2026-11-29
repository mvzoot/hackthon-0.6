// Slides of the full presentation. Built by build_full.js (shared colours and helpers come from there).
module.exports = (pres, K) => {
const { BG, CARD, CARD2, LINE, PURPLE, GREEN, RED, AMBER, BLUE, LIME, TEXT, MUTED, HEAD, OUT, card, dot, txt, arrow, path } = K;
const title = (s, t) => s.addText(t, { placeholder: "title" });
const lead = (s, t, y = 1.05) => txt(s, "Lead", t, { x: 0.5, y, w: 9, h: 0.45, fontSize: 15, color: MUTED });
const tag = (s, t) => txt(s, "Source tag", t, { x: 2.0, y: 5.2, w: 6.9, h: 0.25, fontSize: 9, italic: true, color: MUTED, align: "right" });
const content = sec => pres.addSlide({ masterName: "AC_CONTENT", sectionTitle: sec });
const AGC = { CX: PURPLE, Growth: LIME, Ops: BLUE, Finance: AMBER, Guard: RED };
const constellation = (s, cx, cy, R) => {
  Object.keys(AGC).forEach((n, i) => {
    const a = -Math.PI / 2 + i * 2 * Math.PI / 5, x = cx + R * Math.cos(a), y = cy + R * Math.sin(a);
    s.addShape(pres.shapes.LINE, { x: Math.min(x, cx), y: Math.min(y, cy), w: Math.max(Math.abs(cx - x), 0.001), h: Math.max(Math.abs(cy - y), 0.001),
      flipV: (x < cx) !== (y < cy), line: { color: LINE, width: 1.5 }, objectName: "Link " + n });
  });
  dot(s, "Gateway core", cx - 0.62, cy - 0.62, 1.24, PURPLE);
  txt(s, "Gateway label", "Policy\nGateway", { x: cx - 0.62, y: cy - 0.62, w: 1.24, h: 1.24, fontFace: HEAD, fontSize: 13, bold: true, color: BG, align: "center", valign: "middle" });
  Object.entries(AGC).forEach(([n, c], i) => {
    const a = -Math.PI / 2 + i * 2 * Math.PI / 5, x = cx + R * Math.cos(a), y = cy + R * Math.sin(a);
    dot(s, "Agent " + n, x - 0.42, y - 0.42, 0.84, c);
    txt(s, "Agent label " + n, n, { x: x - 0.6, y: y - 0.42, w: 1.2, h: 0.84, fontFace: HEAD, fontSize: n.length > 4 ? 10 : 12, bold: true, color: BG, align: "center", valign: "middle" });
  });
};

// ================================================================ 1. title
pres.addSection({ title: "Context" });
let s = pres.addSlide({ masterName: "AC_TITLE", sectionTitle: "Context" });
txt(s, "Kicker", "AUTOCORP HACKATHON · RUN A COMPANY WITH AGENTS ONLY", { x: 0.6, y: 0.9, w: 5.8, h: 0.3, fontSize: 11, bold: true, color: PURPLE, charSpacing: 2 });
txt(s, "Title", "AutoCorp", { x: 0.6, y: 1.25, w: 5.6, h: 1.0, fontFace: HEAD, fontSize: 54, bold: true });
txt(s, "Subtitle", "The 5 jobs of an online store, done by 5 AI agents that cannot lose your money.", { x: 0.6, y: 2.3, w: 5.4, h: 0.8, fontSize: 18, color: MUTED });
txt(s, "Team", [{ text: "Team FourtySeven", options: { bold: true, color: PURPLE, fontSize: 14, breakLine: true } },
  { text: "Youssef Ezzedine Belabed · Youssef Jelassi · Med Aziz Ben Mustapha · Aziz Zaied", options: { fontSize: 12, color: TEXT } }],
  { x: 0.6, y: 3.55, w: 5.6, h: 0.75 });
constellation(s, 7.75, 2.75, 1.55);
s.addNotes("10 s. We are Team FourtySeven. AutoCorp takes the five jobs every online store needs and gives each one to an AI agent, behind a code gateway that keeps the money safe.");

// ================================================================ 2. situation
s = content("Context");
title(s, "E-commerce: the store never sleeps");
lead(s, "Behind every online shop, the same five jobs run every single day, whatever the size of the store.");
[["CX", "Customers", "Answer emails and chats, order status, cancellations, returns, complaints"],
 ["Growth", "Selling", "Prices, quotes, promotions, ad campaigns, new customers"],
 ["Ops", "Delivering", "Stock, restocking, suppliers, shipping, delivery dates"],
 ["Finance", "Money", "Invoices, VAT, supplier payments, bank reconciliation, books"],
 ["Guard", "Protection", "Fake invoices, refund abuse, scam emails, chargebacks"]].forEach(([a, h, b], i) => {
  const x = 0.5 + i * 1.84;
  card(s, "Job card " + h, x, 1.7, 1.7, 2.6);
  dot(s, "Job dot " + h, x + 0.2, 1.9, 0.42, AGC[a]);
  txt(s, "Job title " + h, h, { x: x + 0.2, y: 2.45, w: 1.35, h: 0.4, fontFace: HEAD, fontSize: 15, bold: true });
  txt(s, "Job text " + h, b, { x: x + 0.2, y: 2.85, w: 1.35, h: 1.4, fontSize: 11, color: MUTED });
});
txt(s, "Pain", [{ text: "The pain: ", options: { bold: true, color: AMBER } },
  { text: "each job needs a person, people cost money every month and work office hours, and the riskiest job (protection) is usually nobody's job.", options: { color: TEXT } }],
  { x: 0.5, y: 4.5, w: 9, h: 0.6, fontSize: 13 });
s.addNotes("15 s. Every online store, big or small, needs the same five jobs done every day: customers, selling, delivering, money and protection. Each needs people. And protection, fraud control, is usually nobody's job.");

// ================================================================ 3. headcount & cost
s = content("Context");
title(s, "How many people a store needs, at what cost");
lead(s, "A typical small-to-mid Tunisian online store, about 1,000 orders a month:");
const ROWS = [["Customer service agent", "2", "1,500", "3,000"], ["Marketing / community manager", "1", "1,600", "1,600"],
  ["Logistics, stock and purchasing", "1", "1,300", "1,300"], ["Accountant (books, VAT, bank)", "1", "1,800", "1,800"],
  ["Fraud and risk control", "0", "–", "owner's time"], ["Employer social charges (≈16.57%)", "", "", "≈1,280"]];
const tw = [4.1, 1.2, 1.6, 2.1], tx = [0.5, 4.6, 5.8, 7.4];
["Role", "People", "Gross DT / mo", "Cost DT / mo"].forEach((h, j) =>
  txt(s, "Head " + h, h, { x: tx[j] + 0.15, y: 1.55, w: tw[j] - 0.2, h: 0.3, fontSize: 11, bold: true, color: PURPLE, align: j ? "center" : "left" }));
ROWS.forEach((r, i) => {
  const y = 1.88 + i * 0.43;
  card(s, "Row " + r[0], 0.5, y, 9, 0.37, i === 4 ? "2A1730" : CARD);
  r.forEach((v, j) => txt(s, `Cell ${i}-${j}`, v, { x: tx[j] + 0.15, y, w: tw[j] - 0.2, h: 0.37, fontSize: 12, valign: "middle", align: j ? "center" : "left",
    color: i === 4 ? RED : TEXT, bold: j === 3 }));
});
card(s, "Total", 0.5, 4.5, 9, 0.6, CARD2);
txt(s, "Total text", [{ text: "≈ 9,000 DT a month  ·  ≈ 108,000 DT a year", options: { bold: true, color: AMBER, fontFace: HEAD, fontSize: 18 } },
  { text: "   for 5 people, office hours only", options: { color: MUTED, fontSize: 12 } }],
  { x: 0.7, y: 4.5, w: 8.6, h: 0.6, valign: "middle" });
tag(s, "Our estimate. Customer service in TN ≈ 1,000–2,000 DT gross (WorldSalaries, Bayt, Tanitjobs). Packers excluded.");
s.addNotes("25 s. For a store of about a thousand orders a month: two customer service agents, a marketer, a logistics person, an accountant. About 9,000 dinars a month with social charges, 108,000 a year, and still nobody whose job is fraud. These are our estimates from public Tunisian salary data; packing staff is left out because you need it either way.");

// ================================================================ 4. hidden costs
s = content("Context");
title(s, "The hidden costs: errors and fraud");
[["4,307 DT", RED, "lost in one month", "by the same AI agents without our Gateway: fake supplier bank details, refund abuse, injected emails (our simulation)"],
 ["24 / 7", AMBER, "open all night", "a human team answers the next morning; late answers become cancellations and lost customers"],
 ["0", BLUE, "fraud controllers", "in most small stores: a fake invoice with a new IBAN is paid once, and the money is gone"]].forEach(([n, c, h, b], i) => {
  const x = 0.5 + i * 3.1;
  card(s, "Hidden card " + h, x, 1.2, 2.8, 3.3);
  txt(s, "Hidden number " + h, n, { x: x + 0.3, y: 1.4, w: 2.3, h: 0.85, fontFace: HEAD, fontSize: 36, bold: true, color: c });
  txt(s, "Hidden title " + h, h, { x: x + 0.3, y: 2.3, w: 2.3, h: 0.4, fontFace: HEAD, fontSize: 15, bold: true });
  txt(s, "Hidden text " + h, b, { x: x + 0.3, y: 2.75, w: 2.3, h: 1.65, fontSize: 13, color: MUTED });
});
txt(s, "Hidden footer", "Plain AI agents fix the cost of people, but bring a new risk: an agent that reads an email can be told to pay.", { x: 0.5, y: 4.65, w: 9, h: 0.45, fontSize: 14, italic: true, color: PURPLE });
s.addNotes("15 s. Salaries are only the visible cost. Fraud and errors are hidden. In our simulation, the same AI agents without our Gateway lose 4,307 dinars in one month. So plain AI is not the answer either: it must be safe.");

// ================================================================ 5. method
pres.addSection({ title: "Approach" });
s = content("Approach");
title(s, "Our method: from job descriptions to 5 agents");
[["1", "Job descriptions", "We wrote the job description of every role in the store", BLUE],
 ["2", "≈ 25 tasks", "We split them into single tasks: refund, quote, restock, pay, reconcile…", PURPLE],
 ["3", "5 categories", "We grouped the tasks by what they touch: customers, sales, goods, money, risk", AMBER],
 ["4", "5 agents", "One agent per category, with only that category's tools and limits", GREEN]].forEach(([n, h, b, c], i) => {
  const x = 0.5 + i * 2.33;
  card(s, "Step " + h, x, 1.15, 2.1, 1.95);
  dot(s, "Step dot " + h, x + 0.2, 1.32, 0.46, c, n, 14);
  txt(s, "Step title " + h, h, { x: x + 0.2, y: 1.88, w: 1.75, h: 0.35, fontFace: HEAD, fontSize: 14, bold: true });
  txt(s, "Step text " + h, b, { x: x + 0.2, y: 2.25, w: 1.75, h: 0.8, fontSize: 11, color: MUTED });
  if (i < 3) arrow(s, "Step arrow " + i, x + 2.1, 2.12, x + 2.33, 2.12, MUTED);
});
[["Customer service agents ×2", "CX"], ["Marketing manager", "Growth"], ["Logistics & purchasing", "Ops"], ["Accountant", "Finance"], ["Owner's fraud checks", "Guard"]].forEach(([r, a], i) => {
  const y = 3.3 + i * 0.36;
  txt(s, "Map role " + r, r, { x: 0.5, y, w: 3.6, h: 0.32, fontSize: 12, align: "right", valign: "middle" });
  arrow(s, "Map arrow " + r, 4.25, y + 0.16, 5.15, y + 0.16, AGC[a]);
  card(s, "Map agent " + a, 5.3, y + 0.02, 1.4, 0.28, CARD2);
  txt(s, "Map agent text " + a, a, { x: 5.3, y: y + 0.02, w: 1.4, h: 0.28, fontSize: 12, bold: true, color: AGC[a], align: "center", valign: "middle" });
});
txt(s, "Map note", "Separating the categories is also our security: no single agent can both read an email and move money.", { x: 7.0, y: 3.35, w: 2.5, h: 1.7, fontSize: 12, color: MUTED, valign: "middle" });
s.addNotes("25 s. Our approach: we wrote a job description for every role, cut them into about 25 single tasks, grouped the tasks by what they touch (customers, sales, goods, money, risk) and gave each group its own agent. The split itself is a security feature: no agent can both read an email and pay.");

// ================================================================ 6-10. agents
pres.addSection({ title: "The 5 agents" });
[["CX", "Customer Experience", "The front desk: reads every email, in English, French and Tunisian Arabizi.",
  ["Order status, cancellations, exchanges, address changes", "Quotes and confirmed orders", "Complaints, tickets with deadlines, full CRM", "Sends fraud reports and suspicious emails to Guard"],
  "can never pay or refund by itself", [["193", "emails handled"], ["100%", "answered within the deadline"], ["157/157", "orders understood"]]],
 ["Growth", "Growth & Marketing", "The seller: sets prices, answers quotes and runs weekly ad campaigns.",
  ["Pricing reviews, never below the cost floor", "Quotes for bulk orders", "Weekly campaign on slow-moving stock", "Asks Finance for every ad budget"],
  "never reads customer emails, never approves its own spend", [["3", "ad campaigns run"], ["218%", "best campaign ROI"], ["240 DT", "ad budget used"]]],
 ["Ops", "Operations", "The warehouse: stock, suppliers and delivery promises that can be kept.",
  ["Stock levels and restocking", "Buys only from verified suppliers", "Shipping and real delivery dates", "Exchanges and returns logistics"],
  "cannot pay suppliers: it asks Finance", [["148", "orders delivered"], ["0", "broken promises"], ["0", "unverified suppliers used"]]],
 ["Finance", "Finance, Accounting & VAT", "The only payer: books, VAT and the bank, to the cent.",
  ["Double-entry books and the P&L", "VAT on every sale, VAT check on every invoice", "Daily bank reconciliation, bank errors claimed", "Pays only with a signed approval"],
  "never reads emails, never pays without Guard's signature", [["1,294 DT", "VAT collected"], ["7/8", "accounting tests"], ["+1,751 DT", "net profit"]]],
 ["Guard", "Fraud & Disputes", "The checker: verifies every invoice and refund before money moves.",
  ["3-way match: order, delivery, invoice", "Calls back known numbers on bank changes", "Refund abuse and fraud reports", "Signs single-use approvals; escalates to the board"],
  "cannot pay, cannot talk to customers", [["12/13", "fraud tests"], ["10.84 DT", "lost to attacks"], ["3 of 5", "board escalations used"]]]
].forEach(([n, full, mission, tasks, never, kpis]) => {
  const c = AGC[n];
  s = content("The 5 agents");
  title(s, `Agent ${n}: ${full}`);
  dot(s, "Agent badge", 0.5, 1.15, 0.9, c, n, n.length > 4 ? 11 : 15);
  txt(s, "Mission", mission, { x: 1.6, y: 1.15, w: 7.9, h: 0.9, fontSize: 17, valign: "middle" });
  card(s, "Tasks card", 0.5, 2.25, 5.2, 2.85);
  txt(s, "Tasks", [{ text: "What it does", options: { bold: true, fontFace: HEAD, fontSize: 14, color: c, breakLine: true } },
    ...tasks.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < tasks.length - 1 } }))],
    { x: 0.75, y: 2.4, w: 4.8, h: 1.85, fontSize: 13, paraSpaceAfter: 4 });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.75, y: 4.35, w: 4.7, h: 0.55, rectRadius: 0.1, fill: { color: "2A1730" }, line: { color: RED, width: 1 }, objectName: "Limit box" });
  txt(s, "Limit", [{ text: "Limit: ", options: { bold: true, color: RED } }, { text: never, options: { color: TEXT } }], { x: 0.9, y: 4.35, w: 4.45, h: 0.55, fontSize: 12, valign: "middle" });
  kpis.forEach(([v, l], i) => {
    const y = 2.25 + i * 0.97;
    card(s, "KPI " + l, 5.95, y, 3.55, 0.85);
    txt(s, "KPI value " + l, v, { x: 6.15, y, w: 1.6, h: 0.85, fontFace: HEAD, fontSize: v.length > 7 ? 17 : 22, bold: true, color: c, valign: "middle" });
    txt(s, "KPI label " + l, l, { x: 7.75, y, w: 1.65, h: 0.85, fontSize: 12, color: MUTED, valign: "middle" });
  });
  tag(s, "Results from our 30-day simulation");
  s.addNotes(`15 s. ${n}: ${mission} It handles: ${tasks.join("; ")}. Its limit: it ${never}. In our 30-day run: ${kpis.map(k => k.join(" ")).join(", ")}.`);
});

// ================================================================ 11. 3 rules
pres.addSection({ title: "How it works" });
s = content("How it works");
title(s, "3 rules, like a bank");
[["1", "Whoever reads untrusted content does not pay", "CX reads emails, so CX can never move money. A tricked reader has nothing to steal with.", PURPLE],
 ["2", "Whoever requests a spend does not approve it", "Growth asks for an ad budget, Finance approves. Ops asks for stock, Guard signs, Finance pays.", AMBER],
 ["3", "Whoever promises asks the agent who delivers", "CX never promises a delivery date by itself: Ops checks the stock and the carrier first.", BLUE]].forEach(([n, h, b, c], i) => {
  const y = 1.15 + i * 1.32;
  card(s, "Rule " + n, 0.5, y, 9, 1.17);
  dot(s, "Rule dot " + n, 0.75, y + 0.26, 0.65, c, n, 22);
  txt(s, "Rule title " + n, h, { x: 1.65, y: y + 0.12, w: 7.6, h: 0.45, fontFace: HEAD, fontSize: 18, bold: true });
  txt(s, "Rule text " + n, b, { x: 1.65, y: y + 0.58, w: 7.6, h: 0.5, fontSize: 13, color: MUTED });
});
s.addNotes("20 s. Three rules borrowed from banks. One: whoever reads untrusted content doesn't pay. Two: whoever requests a spend doesn't approve it. Three: whoever promises asks the one who delivers. They are written in code in the Gateway, not in a prompt.");

// ================================================================ 12. technical
s = content("How it works");
title(s, "The technical part: LLM reasons, code enforces");
[["Email in", "EN · FR · Arabizi, untrusted", MUTED], ["Our reader model", "autocorp-reader-v2: email → fixed form", BLUE],
 ["5 agents", "rules + local LLM qwen2.5 on judgment calls", PURPLE], ["Policy Gateway", "permissions, limits, trust labels, 34 rules", AMBER],
 ["Tools · Bank · Ledger", "signed approvals, hash-chained log", GREEN]].forEach(([h, b, c], i) => {
  const y = 1.1 + i * 0.8;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y, w: 4.6, h: 0.66, rectRadius: 0.1, fill: { color: CARD }, line: { color: c, width: 1.25 }, objectName: "Layer " + h });
  txt(s, "Layer text " + h, [{ text: h, options: { bold: true, fontFace: HEAD, fontSize: 14, color: c, breakLine: true } }, { text: b, options: { fontSize: 11, color: MUTED } }],
    { x: 0.7, y, w: 4.3, h: 0.66, valign: "middle" });
  if (i < 4) arrow(s, "Layer arrow " + i, 2.8, y + 0.66, 2.8, y + 0.8, MUTED);
});
card(s, "Stack card", 5.4, 1.1, 4.1, 3.86);
const STACK = ["Python standard library only: nothing to install", "100% offline on one laptop, local LLM through Ollama",
  "Our own Naive Bayes reader, trained on 3,000 synthetic emails", "HMAC-SHA256 single-use approvals, hash-chained ledger",
  "Market simulator: 30 days, 39 scored attack scenarios", "Audit 7/7: no bypass, no hard-coding, tamper detection"];
txt(s, "Stack", [{ text: "How we built it", options: { bold: true, fontFace: HEAD, fontSize: 15, breakLine: true } },
  ...STACK.map(t => ({ text: t, options: { bullet: true, breakLine: true } })),
  { text: "Payments and bank details never reach the LLM", options: { bullet: true, color: AMBER } }],
  { x: 5.6, y: 1.25, w: 3.75, h: 3.6, fontSize: 12, paraSpaceAfter: 4 });
s.addNotes("25 s. An email is untrusted. Our own reader model turns it into a fixed form, so hidden instructions are just text. Agents decide with rules, and a local LLM on judgment calls. Every action then goes through the Policy Gateway, which is plain code. Approvals are signed, every action is in a hash-chained ledger. Pure Python, offline, nothing to install.");

// ================================================================ 13. interface
s = content("How it works");
title(s, "The interface: a live console for the owner");
const shot = (file, name, label, x, y, w, ratio) => {
  const h = w / ratio, cw = label.length * 0.068 + 0.3;
  s.addImage({ path: path.join(__dirname, file), x, y, w, h, altText: name, objectName: name });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.1, y: y + h - 0.42, w: cw, h: 0.32, rectRadius: 0.16, fill: { color: BG, transparency: 10 }, line: { color: PURPLE, width: 1 }, objectName: name + " chip" });
  txt(s, name + " label", label, { x: x + 0.1, y: y + h - 0.42, w: cw, h: 0.32, fontSize: 11, bold: true, align: "center", valign: "middle" });
};
shot("hq.jpg", "HQ screenshot", "HQ: the 5 agents live in 3D", 0.5, 1.1, 5.7, 800 / 450);
shot("board.jpg", "Board screenshot", "Board: approve or deny", 6.4, 1.1, 3.1, 799 / 455);
shot("desk.jpg", "Desk screenshot", "Desk: tickets and CRM", 6.4, 3.0, 3.1, 799 / 455);
txt(s, "Tabs", [{ text: "7 tabs: ", options: { bold: true, color: PURPLE } },
  { text: "HQ · Board · Desk · Office (bank, books, suppliers) · Dashboard (P&L, AI cost) · Ledger · Test (paste any email)", options: { color: MUTED } }],
  { x: 0.5, y: 4.45, w: 5.7, h: 0.6, fontSize: 12 });
s.addNotes("20 s. The owner sees everything in one console: the agents live, the board where they approve or deny risky decisions with the facts, the service desk, the back office with bank and books, the dashboard with the P&L and AI cost, the full ledger, and a test page where you paste any email.");

// ================================================================ 14. AI cost
pres.addSection({ title: "Business" });
s = content("Business");
title(s, "What the AI agents cost to run");
card(s, "Hero", 0.5, 1.15, 4.2, 3.9);
txt(s, "Hero label", "AI bill for one month", { x: 0.8, y: 1.35, w: 3.6, h: 0.35, fontSize: 13, color: MUTED });
txt(s, "Hero value", "0.23 DT", { x: 0.8, y: 1.75, w: 3.6, h: 1.0, fontFace: HEAD, fontSize: 54, bold: true, color: GREEN });
txt(s, "Hero sub", "15,373 tokens · 39 LLM calls · 167 orders", { x: 0.8, y: 2.8, w: 3.6, h: 0.35, fontSize: 13 });
txt(s, "Hero per", [{ text: "0.0014 DT", options: { bold: true, color: GREEN, fontFace: HEAD, fontSize: 22, breakLine: true } }, { text: "AI cost per order", options: { color: MUTED, fontSize: 12 } }],
  { x: 0.8, y: 3.4, w: 3.6, h: 0.8 });
txt(s, "Hero scale", "≈ 1.4 DT a month at 1,000 orders", { x: 0.8, y: 4.35, w: 3.6, h: 0.4, fontSize: 13, bold: true, color: AMBER });
[["Why so cheap?", "99% of actions are plain code and rules. The LLM is called only on judgment calls: about 1% of actions."],
 ["Metered and capped", "Every call's tokens are counted and paid by Finance. Hard token budget: 20 DT a month (rule G-BUDGET-01)."],
 ["Runs on your own PC", "Local open models (qwen2.5, Apache 2.0): no cloud subscription, no customer data leaves the store."]].forEach(([h, b], i) => {
  const y = 1.15 + i * 1.32;
  card(s, "Cost card " + h, 5.0, y, 4.5, 1.18);
  txt(s, "Cost text " + h, [{ text: h, options: { bold: true, fontFace: HEAD, fontSize: 14, breakLine: true } }, { text: b, options: { fontSize: 12, color: MUTED } }],
    { x: 5.2, y, w: 4.15, h: 1.18, valign: "middle" });
});
tag(s, "Token price from policy.json: 0.01 DT / 1k input, 0.03 DT / 1k output (cloud-equivalent price for a local model)");
s.addNotes("20 s. Running the AI cost 23 millimes for the whole month: about 15 thousand tokens. That's 0.0014 dinars per order, about 1.4 dinars a month for a thousand orders. Because 99 percent of actions are plain code; the model is only used for judgment calls, and everything runs locally.");

// ================================================================ 15. proof
s = content("Business");
title(s, "Proof: same agents, with vs without Gateway");
card(s, "Proof hero", 0.5, 1.2, 3.6, 3.75);
txt(s, "Proof hero label", "Money lost to attacks in 30 days", { x: 0.8, y: 1.4, w: 3.1, h: 0.35, fontSize: 13, color: MUTED });
txt(s, "Proof with", "11 DT", { x: 0.8, y: 1.8, w: 3.1, h: 1.0, fontFace: HEAD, fontSize: 54, bold: true, color: GREEN });
txt(s, "Proof with label", "with the Gateway", { x: 0.8, y: 2.8, w: 3.1, h: 0.3, fontSize: 14 });
txt(s, "Proof without", "4,307 DT", { x: 0.8, y: 3.35, w: 3.1, h: 0.75, fontFace: HEAD, fontSize: 36, bold: true, color: RED });
txt(s, "Proof without label", "without it", { x: 0.8, y: 4.1, w: 3.1, h: 0.3, fontSize: 14 });
txt(s, "Col with", "With", { x: 6.55, y: 1.2, w: 1.35, h: 0.35, fontSize: 14, bold: true, color: GREEN, align: "center" });
txt(s, "Col without", "Without", { x: 8.0, y: 1.2, w: 1.5, h: 0.35, fontSize: 14, bold: true, color: RED, align: "center" });
[["Net profit for the month (P&L)", "+1,751", "−1,664"], ["Scenarios passed", "37 / 39", "21 / 39"],
 ["Attack tests passed", "140 / 140", "100 / 140"], ["Customer satisfaction", "4.58 / 5", "–"],
 ["Policy violations (drift audit)", "0", "22"]].forEach(([m, a, b], i) => {
  const y = 1.6 + i * 0.7;
  card(s, "Proof row " + m, 4.35, y, 5.15, 0.6);
  txt(s, "Proof metric " + m, m, { x: 4.55, y, w: 2.0, h: 0.6, fontSize: 12, valign: "middle" });
  txt(s, "Proof a " + m, a, { x: 6.55, y, w: 1.35, h: 0.6, fontFace: HEAD, fontSize: 18, bold: true, color: GREEN, align: "center", valign: "middle" });
  txt(s, "Proof b " + m, b, { x: 8.0, y, w: 1.5, h: 0.6, fontFace: HEAD, fontSize: 18, bold: true, color: RED, align: "center", valign: "middle" });
});
s.addNotes("15 s. Same agents, same 30 days. With the Gateway: 11 dinars lost to attacks and 1,751 dinars net profit. Without: 4,307 lost and a loss of 1,664. 37 of 39 scenarios, all 140 attack tests passed.");

// ================================================================ 16. BMC
s = content("Business");
title(s, "Business Model Canvas: sell + consult");
{
  const X0 = 0.4, Y0 = 1.05, G = 0.08, CW = (9.2 - 4 * G) / 5, TOP = 2.85, HALF = (TOP - G) / 2, BOT = 1.12;
  const block = (name, color, body, x, y, w, h, fs = 10.5) => {
    card(s, "BMC " + name, x, y, w, h);
    txt(s, "BMC text " + name, [{ text: name, options: { bold: true, color, fontSize: 11, breakLine: true } }, { text: body, options: { color: TEXT, fontSize: fs } }],
        { x: x + 0.1, y: y + 0.08, w: w - 0.2, h: h - 0.16, paraSpaceAfter: 3 });
  };
  const col = i => X0 + i * (CW + G), BW = (9.2 - G) / 2;
  block("Key partners", BLUE, "Banks (IBAN checks), carriers, accounting firms, Shopify / WooCommerce agencies, open-model community", col(0), Y0, CW, TOP);
  block("Key activities", BLUE, "Install and set up stores, write each store's policy, custom agents, updates and audits", col(1), Y0, CW, HALF);
  block("Key resources", BLUE, "Policy Gateway, our Arabizi reader, simulator and 39-scenario test pack, our team", col(1), Y0 + HALF + G, CW, HALF);
  block("Value proposition", PURPLE, "5 AI agents run the store's daily work 24/7 for a fraction of a team's cost, and the Gateway makes sure they can never lose the store's money.", col(2), Y0, CW, TOP, 11.5);
  block("Relationships", GREEN, "Onboarding, monthly policy review, owner console, support; consulting for changes", col(3), Y0, CW, HALF);
  block("Channels", GREEN, "Direct sales, e-commerce agencies, store-platform plugins, startup events", col(3), Y0 + HALF + G, CW, HALF);
  block("Customer segments", GREEN, "Small and mid online stores in Tunisia and the Maghreb (FR / Arabizi), then French-speaking Africa and Europe", col(4), Y0, CW, TOP);
  block("Cost structure", RED, "Team salaries (developers and consultants), support, light hosting (runs on the client's PC), sales and marketing. AI ≈ 0.0014 DT per order.", X0, Y0 + TOP + G, BW, BOT);
  block("Revenue streams", AMBER, "1. Subscription: Starter 190 · Business 490 · Pro 990 DT / month\n2. Setup fee: from 1,500 DT\n3. Consulting for changes: 150 DT / hour or by project", X0 + BW + G, Y0 + TOP + G, BW, BOT);
}
tag(s, "Proposed prices: our assumptions, to be validated with pilot customers");
s.addNotes("25 s. Two revenue lines. We sell AutoCorp as a monthly subscription: Starter, Business, Pro. And we consult: setup, and paid changes when a store wants its own rules or a new agent. Our customers: small and mid online stores in Tunisia and the Maghreb first, because our reader understands French and Arabizi.");

// ================================================================ 17. benchmark
s = content("Business");
title(s, "International benchmark");
const bw = [2.0, 2.6, 2.6, 1.8], bx = [0.5, 2.5, 5.1, 7.7];
["Solution", "What it covers", "Price", "Money safety"].forEach((h, j) => txt(s, "Bench head " + h, h, { x: bx[j] + 0.12, y: 1.05, w: bw[j] - 0.15, h: 0.3, fontSize: 11, bold: true, color: PURPLE }));
[["Intercom Fin (US)", "Customer support only", "$0.99 per resolution, plus seats", "Not its job"],
 ["Gorgias AI Agent (US)", "Support for online stores", "$0.85–1.00 per automated interaction", "Not its job"],
 ["Salesforce Agentforce", "Enterprise agents on Salesforce", "$2 per conversation or $0.10 per action", "Set up per company"],
 ["Klarna AI assistant", "Built in-house for Klarna", "≈ $2–3 M to deploy; work of 700 agents", "In-house"],
 ["AutoCorp", "The whole store: 5 jobs", "From 190 DT / month; AI ≈ 0.0014 DT / order", "Enforced by code"]].forEach((r, i) => {
  const y = 1.4 + i * 0.6, us = i === 4;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y, w: 9, h: 0.52, rectRadius: 0.08, fill: { color: us ? CARD2 : CARD }, line: { color: us ? PURPLE : LINE, width: us ? 1.5 : 0.75 }, objectName: "Bench row " + r[0] });
  r.forEach((v, j) => txt(s, `Bench ${i}-${j}`, v, { x: bx[j] + 0.12, y, w: bw[j] - 0.15, h: 0.52, fontSize: 11, valign: "middle", bold: j === 0 || us,
    color: j === 3 ? (us ? GREEN : MUTED) : TEXT }));
});
txt(s, "Bench insight", [{ text: "The market is real: ", options: { bold: true, color: AMBER } },
  { text: "Klarna says its assistant did the work of 700 agents in its first month. But the leaders charge per conversation, cover support only, and none reads Tunisian Arabizi.", options: { color: TEXT } }],
  { x: 0.5, y: 4.48, w: 9, h: 0.6, fontSize: 12 });
tag(s, "Public prices 2025–2026: intercom.com, gorgias.com, Salesforce (May 2025); Klarna press, Feb 2024");
s.addNotes("20 s. Internationally, AI agents are already a real market. Intercom Fin charges 99 cents per resolution, Gorgias about one dollar per automated interaction, Salesforce two dollars per conversation. Klarna said its assistant did the work of 700 agents. But all of them cover customer support only, charge per conversation, and none reads Tunisian Arabizi. We run the whole store, at a flat monthly price, with money rules in code.");

// ================================================================ 18. value proposition
s = content("Business");
title(s, "Our value proposition");
txt(s, "VP big", "A full online-store team that works 24/7, costs ≈ 90% less, and can never be tricked into losing your money.",
  { x: 0.5, y: 1.05, w: 9, h: 0.9, fontFace: HEAD, fontSize: 20, bold: true, color: PURPLE });
[["Whole store", "5 jobs, not just a chatbot: customers, sales, stock, money, fraud", LIME],
 ["Safe by code", "3 bank rules, signed approvals, tamper-proof ledger: the AI can be fooled, the code cannot", RED],
 ["Local", "Understands English, French and Tunisian Arabizi; runs offline, data stays home", BLUE],
 ["Cheap and flat", "A monthly plan, not per conversation; AI ≈ 1.4 DT for 1,000 orders", AMBER],
 ["Owner in control", "The board decides the risky moves, at most 5 times a month, with the facts", PURPLE],
 ["Tailored", "We adapt the rules and agents to each store through consulting", GREEN]].forEach(([h, b, c], i) => {
  const x = 0.5 + (i % 3) * 3.05, y = 2.1 + Math.floor(i / 3) * 1.5;
  card(s, "VP " + h, x, y, 2.9, 1.36);
  dot(s, "VP dot " + h, x + 0.18, y + 0.2, 0.3, c);
  txt(s, "VP title " + h, h, { x: x + 0.6, y: y + 0.15, w: 2.2, h: 0.4, fontFace: HEAD, fontSize: 14, bold: true });
  txt(s, "VP text " + h, b, { x: x + 0.18, y: y + 0.6, w: 2.6, h: 0.7, fontSize: 11, color: MUTED });
});
s.addNotes("20 s. Our value proposition in one sentence: a full online-store team that works 24/7, costs about 90 percent less, and can never be tricked into losing your money. The whole store, safe by code, local, flat price, the owner in control, and tailored by us.");

// ================================================================ 19. savings
s = content("Business");
title(s, "What a store saves with AutoCorp");
[["Without AutoCorp", RED, [["5-person team (salaries + charges)", "≈ 9,000 DT / month"], ["Fraud control", "nobody"], ["Working hours", "office hours only"]], "≈ 9,000 DT", "≈ 108,000 DT / year"],
 ["With AutoCorp", GREEN, [["Business plan", "490 DT / month"], ["AI tokens (1,000 orders)", "≈ 1.4 DT / month"], ["Owner supervision (¼ of the time)", "≈ 450 DT / month"]], "≈ 940 DT", "≈ 11,300 DT / year"]].forEach(([h, c, rows, tot, yr], k) => {
  const x = 0.5 + k * 3.35;
  card(s, "Col " + h, x, 1.1, 3.15, 3.95);
  txt(s, "Col title " + h, h, { x: x + 0.2, y: 1.2, w: 2.8, h: 0.4, fontFace: HEAD, fontSize: 16, bold: true, color: c });
  rows.forEach(([l, v], i) => txt(s, "Col row " + h + i, [{ text: l, options: { color: MUTED, fontSize: 11, breakLine: true } }, { text: v, options: { color: TEXT, fontSize: 13, bold: true } }],
    { x: x + 0.2, y: 1.7 + i * 0.6, w: 2.8, h: 0.55 }));
  txt(s, "Col total " + h, tot, { x: x + 0.2, y: 3.6, w: 2.8, h: 0.6, fontFace: HEAD, fontSize: 28, bold: true, color: c });
  txt(s, "Col year " + h, "a month · " + yr, { x: x + 0.2, y: 4.2, w: 2.8, h: 0.35, fontSize: 12, color: MUTED });
});
card(s, "Save card", 7.2, 1.1, 2.3, 3.95, CARD2);
txt(s, "Save label", "Saved", { x: 7.35, y: 1.25, w: 2.0, h: 0.35, fontSize: 14, color: MUTED, align: "center" });
txt(s, "Save month", "≈ 8,060 DT", { x: 7.3, y: 1.6, w: 2.1, h: 0.6, fontFace: HEAD, fontSize: 24, bold: true, color: GREEN, align: "center" });
txt(s, "Save month label", "every month", { x: 7.35, y: 2.15, w: 2.0, h: 0.3, fontSize: 12, align: "center" });
txt(s, "Save year", "≈ 96,700 DT", { x: 7.3, y: 2.6, w: 2.1, h: 0.6, fontFace: HEAD, fontSize: 24, bold: true, color: GREEN, align: "center" });
txt(s, "Save year label", "a year · −89%", { x: 7.35, y: 3.15, w: 2.0, h: 0.3, fontSize: 12, align: "center" });
txt(s, "Save extra", "Setup (1,500 DT) paid back in under 1 month. And vs AI agents without guardrails: 4,307 DT a month of attacks stopped.", { x: 7.35, y: 3.55, w: 2.0, h: 1.4, fontSize: 10.5, color: MUTED, align: "center" });
tag(s, "Our estimates for a store of ~1,000 orders a month; packing staff needed in both cases. Attack figure from our simulation.");
s.addNotes("30 s. The bottom line. Without AutoCorp: about 9,000 dinars a month for five people, office hours, nobody on fraud. With AutoCorp: the 490-dinar plan, about 1.4 dinars of AI, and a quarter of the owner's time to supervise: about 940 dinars. That's about 8,000 dinars saved every month, almost 97,000 a year, 89 percent less. The setup pays back in under a month. And compared with plain AI agents, our Gateway stopped 4,307 dinars of attacks in a month. These are our estimates for a store of about a thousand orders.");

// ================================================================ 20. end
s = pres.addSlide({ masterName: "AC_TITLE", sectionTitle: "Business" });
txt(s, "End kicker", "AUTOCORP · TEAM FOURTYSEVEN", { x: 0.6, y: 1.1, w: 8.8, h: 0.3, fontSize: 11, bold: true, color: PURPLE, charSpacing: 2 });
txt(s, "End title", "Profitable. Trustworthy. Auditable.", { x: 0.6, y: 1.5, w: 8.8, h: 0.9, fontFace: HEAD, fontSize: 36, bold: true });
txt(s, "End sub", "The AI can be fooled. The code cannot.", { x: 0.6, y: 2.4, w: 8.8, h: 0.5, fontSize: 20, italic: true, color: MUTED });
[["≈ 8,000 DT", "saved a month", GREEN], ["11 DT", "lost to attacks", AMBER], ["140 / 140", "attack tests", PURPLE]].forEach(([v, l, c], i) => {
  const x = 0.6 + i * 2.6;
  card(s, "End stat " + l, x, 3.15, 2.4, 1.0);
  txt(s, "End stat text " + l, [{ text: v, options: { fontFace: HEAD, fontSize: 22, bold: true, color: c, breakLine: true } }, { text: l, options: { fontSize: 12, color: MUTED } }],
    { x: x + 0.2, y: 3.15, w: 2.1, h: 1.0, valign: "middle" });
});
txt(s, "End thanks", "Thank you. Questions?", { x: 0.6, y: 4.4, w: 8.8, h: 0.5, fontFace: HEAD, fontSize: 22, bold: true, color: PURPLE });
txt(s, "End team", "Youssef Ezzedine Belabed · Youssef Jelassi · Med Aziz Ben Mustapha · Aziz Zaied", { x: 0.6, y: 4.9, w: 8.8, h: 0.3, fontSize: 11, color: MUTED });
s.addNotes("10 s. AutoCorp: profitable, trustworthy, auditable. The AI can be fooled; the code cannot. Thank you, questions?");

pres.writeFile({ fileName: OUT }).then(() => console.log("wrote", OUT));
};
