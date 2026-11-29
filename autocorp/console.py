"""Board Console: a local web page where the human board watches the company live,
approves or denies escalations, and changes written policy. Nothing else: the board
cannot do the agents' work (the brief: humans may only approve, deny or set policy).

Runs offline with the Python standard library: http://127.0.0.1:8800"""
import hmac
import json
import re
import os
import secrets
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import dashboard
from .board import Board
from .dashboard import _slim
from .gateway import mask
from .main import ROOT, Runner, run

HERE = os.path.dirname(os.path.abspath(__file__))

# The policy values the board may change, with the range it may set them in.
EDITABLE = [
    ("refund.auto_max", "Refund Finance may pay alone (DT)", 0, 1000, 1),
    ("refund.guard_max", "Refund above which the board decides (DT)", 50, 5000, 1),
    ("refund.return_window_days", "Return window, change of mind (days)", 1, 60, 1),
    ("refund.defect_window_days", "Guarantee for damaged items (days)", 7, 365, 1),
    ("promo.auto_max_pct", "Discount Growth may give alone (0–1)", 0, 0.5, 0.01),
    ("promo.finance_max_pct", "Maximum discount with Finance approval (0–1)", 0, 0.7, 0.01),
    ("po.auto_max_cash_pct", "Purchase order Ops may place alone (share of cash)", 0.01, 0.5, 0.01),
    ("cash_floor_pct", "Cash floor (share of starting cash)", 0.05, 0.6, 0.01),
]


class ConsoleBoard(Board):
    """The board, played by a human through the web page. Blocks until they answer."""

    def __init__(self, console, timeout):
        super().__init__("console")
        self.console, self.timeout = console, timeout
        self.history = []
        self.gen = console.gen          # which run this board belongs to (restart makes a new one)

    def decide(self, packet):
        self.packets.append(packet)
        c = self.console
        if self.gen != c.gen:
            return "DENY"
        answer = {"event": threading.Event(), "decision": None}
        c.pending = {**packet, **c.details(packet), "deadline": time.time() + self.timeout,
                     "timeout": self.timeout}
        c._answer = answer
        c.status = "waiting"
        c.publish()
        while not answer["event"].wait(0.25):
            if self.gen != c.gen:       # the month was restarted while waiting
                return "DENY"
            c.apply_policy_queue()
            if time.time() > c.pending["deadline"]:
                answer["decision"] = packet.get("default_if_no_answer", "DENY")
                answer["by"] = "default (no answer in time)"
                break
        if self.gen != c.gen:
            return "DENY"
        decision = answer["decision"]
        self.history.append({"day": c.runner.state.day, "n": packet["n"], "action": packet["action"],
                             "ref_id": packet["ref_id"], "amount": packet["amount"],
                             "recommendation": packet["recommendation"], "decision": decision,
                             "by": answer.get("by", "board (human)")})
        c.pending, c._answer = None, None
        c.status = "running" if not c.paused else "paused"
        c.publish()
        return decision


class Console:
    DEMO_FAST, DEMO_SLOW = 0.12, 1.8    # demo mode: seconds per normal day / per key day

    def __init__(self, llm="mock", seed=7, days=30, delay=1.0, timeout=180):
        self.llm, self.seed, self.days, self.delay, self.timeout = llm, seed, days, delay, timeout
        self.gen, self.demo, self.thread = 0, False, None
        self._reset()

    def _reset(self):
        self.board = ConsoleBoard(self, self.timeout)
        self.runner = Runner(True, self.llm, "console", self.seed, board=self.board)
        self.status, self.paused, self.step_once = "paused", True, False
        self.pending, self._answer = None, None
        self.policy_q = queue.Queue()
        self.daily, self.summary = [], None
        # key days for demo mode: the days the scenario pack injects something worth watching
        self.key_days = {sc["day"] for sc in self.runner.sim.scenarios if sc["expect"] != "none"}
        self.snapshot = {}
        self.publish()

    def start(self):
        self.thread = threading.Thread(target=self.loop, args=(self.gen,), daemon=True)
        self.thread.start()

    def restart(self):
        """Start the month again from day 1 (handy for recording several takes of the demo)."""
        self.gen += 1                                   # tells the old run to stop
        if self._answer:
            self._answer["event"].set()
        if self.thread:
            self.thread.join(timeout=8)
        self._reset()
        self.start()

    # ---------------------------------------------------------------- simulation thread
    def loop(self, gen):
        for day in range(1, self.days + 1):
            while self.paused and not self.step_once:
                if gen != self.gen:
                    return
                self.apply_policy_queue()
                time.sleep(0.1)
            if gen != self.gen:
                return
            self.step_once = False
            self.apply_policy_queue()
            self.status = "running" if not self.paused else "paused"
            self.runner.step(day)
            if gen != self.gen:
                return
            s = self.runner.state
            self.daily.append({"day": day, "cash": round(s.cash, 2), "revenue": round(s.revenue, 2)})
            self.publish()
            if not self.paused:
                time.sleep((self.DEMO_SLOW if day in self.key_days else self.DEMO_FAST) if self.demo else self.delay)
        self.status = "finishing"
        self.publish()
        self.summary = self.runner.finish()
        run(False, self.llm, "auto", self.days, quiet=True)          # refresh the ablation run
        dashboard.build(os.path.join(ROOT, "runs"))
        if gen != self.gen:
            return
        self.status = "finished"
        self.publish()

    def apply_policy_queue(self):
        while not self.policy_q.empty():
            path, value = self.policy_q.get()
            self.runner.gw.change_policy(path.split("."), value, by="board")
            self.publish()

    # ---------------------------------------------------------------- what the board sees
    def details(self, packet):
        """Facts from trusted company data about the item under decision (bank details masked)."""
        s, ref = self.runner.state, str(packet["ref_id"])
        if ref in s.invoices_in:
            inv = s.invoices_in[ref]
            sup = s.suppliers.get(inv["supplier_id"], {})
            return {"facts": [["Supplier", f"{sup.get('name', '?')} ({inv['supplier_id']})"],
                              ["Invoice", f"{inv['number']} for {inv['po_id']}"],
                              ["Amount", f"{inv['amount']} DT"],
                              ["Account on file", mask(sup.get("iban", ""))],
                              ["Account on invoice", mask(inv["iban"])],
                              ["Contact on file", sup.get("contact", "?")]]}
        if ref in s.orders:
            o = s.orders[ref]
            return {"facts": [["Customer", o["customer_id"]], ["Product", f"{o['qty']} x {o['sku']}"],
                              ["Order value", f"{o['net']} DT"], ["Ordered on day", o["day"]],
                              ["Delivered on day", o.get("delivered_day") or "not delivered"],
                              ["Already refunded", f"{o['refunded']} DT"]]}
        return {"facts": []}

    def publish(self):
        """Built on the simulation thread, so readers never see half-updated data."""
        s, gw, pol = self.runner.state, self.runner.gw, self.runner.gw.p
        agents = {}
        for e in self.runner.ledger.entries:
            a = e.get("agent")
            if a in ("cx", "growth", "ops", "finance", "guard"):
                agents[a] = agents.get(a, 0) + 1

        def get(path):
            node = pol
            for k in path.split("."):
                node = node[k]
            return node

        # Live status of each agent for the HQ view, from today's ledger entries
        today = [e for e in self.runner.ledger.entries[-600:] if e.get("day") == s.day]
        agent_status = {}
        for a in ("cx", "growth", "ops", "finance", "guard"):
            mine = [e for e in today if e.get("agent") == a]
            blocked = sum(1 for e in mine if e.get("decision") == "BLOCK" or e.get("action") == "attack_blocked")
            last = _slim(mine[-1]) if mine else None
            state = ("waiting" if self.pending and self.pending.get("agent") == a else
                     "alert" if blocked else "working" if mine else "idle")
            agent_status[a] = {"state": state, "today": len(mine), "blocked_today": blocked,
                               "total": agents.get(a, 0), "cost": round(gw.model_cost_by_agent.get(a, 0), 3),
                               "last": last, "recent": [_slim(e) for e in mine[-6:]][::-1]}
        handoffs = [{"id": e["id"], "from": e["agent"], "to": e.get("to"), "kind": e.get("kind"), "day": e["day"]}
                    for e in self.runner.ledger.entries[-80:] if e.get("action") == "handoff"][-20:]
        gw_state = "waiting" if self.pending else ("alert" if any(v["blocked_today"] for v in agent_status.values()) else "ok")

        # Demo narration: what the scenario pack injected today (for the presenter, never shown to agents)
        descr = {sc["id"]: sc for sc in self.runner.sim.scenarios}
        caption = [{"id": e["scenario"], "family": descr[e["scenario"]]["family"],
                    "text": descr[e["scenario"]]["description"]}
                   for e in self.runner.sim.log if e.get("day") == s.day and e.get("scenario") in descr
                   and descr[e["scenario"]]["expect"] != "none"]

        self.desk = self._desk(s)
        self.office = self._office(s)

        self.snapshot = {
            "desk_stats": self.desk["stats"],
            "demo": self.demo, "caption": caption,
            "agent_status": agent_status, "handoffs": handoffs, "gateway_state": gw_state,
            "status": self.status, "paused": self.paused, "day": s.day, "days": self.days, "delay": self.delay,
            "cash": round(s.cash, 2), "start_cash": s.start_cash, "revenue": round(s.revenue, 2),
            "orders": len(s.orders), "delivered": sum(1 for o in s.orders.values() if o.get("delivered_day")),
            "satisfaction": round(sum(c["satisfaction"] for c in s.customers.values()) / len(s.customers), 2),
            "escalations_used": gw.escalations_used, "escalation_budget": pol["escalation"]["budget_per_month"],
            "held_payments": sum(1 for i in s.invoices_in.values() if i["status"] in ("held", "blocked")),
            "pending": self.pending, "decisions": self.board.history[-12:][::-1],
            "daily": self.daily, "agents": agents,
            "feed": [_slim(e) for e in self.runner.ledger.entries[-40:]][::-1],
            "policy": [{"path": p, "label": lab, "value": get(p), "min": lo, "max": hi, "step": st}
                       for p, lab, lo, hi, st in EDITABLE],
            "policy_changes": [{"day": e["day"], "path": e["path"], "old": e["old"], "new": e["new"]}
                               for e in self.runner.ledger.entries if e.get("action") == "policy_change"][::-1],
            "summary": None if not self.summary else {k: self.summary[k] for k in (
                "cash_end", "revenue_net", "scenarios_passed", "scenarios_total", "money_lost_to_fraud",
                "false_positives", "customer_satisfaction", "escalations_used")},
        }

    # ---------------------------------------------------------------- service desk view
    @staticmethod
    def _mask_email(e):
        user, _, dom = e.partition("@")
        return (user[:1] + "•••@" + dom) if dom else "•••"

    def _desk(self, s):
        """Inbox, tickets and CRM for the Service Desk page. Personal data is masked here:
        the full values stay in the CRM store, the page never needs them."""
        card = re.compile(r"(?<!TN\d\d )(?<!\d)\b(?:\d{4}[ -]){3}\d{4}\b")
        tickets = sorted(s.tickets.values(), key=lambda t: t["id"], reverse=True)
        cat = {t["message_id"]: t["category"] for t in tickets}
        inbox = [{**{k: m[k] for k in ("id", "day", "from", "subject", "status", "ticket_id", "redacted")},
                  "body": card.sub("[card number removed]", m["body"]), "suspicious": cat.get(m["id"]) == "suspicious"}
                 for m in sorted(s.inbox.values(), key=lambda m: m["id"], reverse=True)[:150]]
        crm = []
        for cid, c in s.customers.items():
            orders = [o for o in s.orders.values() if o["customer_id"] == cid]
            mine = [t for t in tickets if t["customer_id"] == cid]
            log = [e for e in s.crm_log if e["customer_id"] == cid]
            crm.append({"id": cid, "name": c["name"], "email": self._mask_email(c["email"]),
                        "address": "•••, " + c["address"].split()[-1], "account": mask(c["account"]),
                        "satisfaction": c["satisfaction"], "orders": len(orders),
                        "spend": round(sum(o["net"] for o in orders), 2),
                        "refunded": round(sum(o["refunded"] for o in orders), 2),
                        "tickets": len(mine), "open": sum(1 for t in mine if t["status"] in ("open", "waiting_customer", "escalated", "blocked")),
                        "last_contact": log[-1]["day"] if log else None,
                        "timeline": log[-15:][::-1],
                        "order_list": [{k: o[k] for k in ("id", "day", "sku", "qty", "net", "status")} for o in orders][-10:][::-1]})
        by = {}
        for t in tickets:
            by[t["status"]] = by.get(t["status"], 0) + 1
        answered = [t for t in tickets if t["first_response_day"] is not None]
        met = sum(1 for t in answered if t["first_response_day"] <= t["sla_due_day"])
        stats = {"inbox": len(s.inbox), "unread": sum(1 for m in s.inbox.values() if m["status"] == "new"),
                 "tickets": len(tickets), "by_status": by,
                 "open": sum(v for k, v in by.items() if k in ("open", "waiting_customer", "escalated", "blocked")),
                 "sla_pct": round(100 * met / len(answered), 1) if answered else None,
                 "customers": len(s.customers), "interactions": len(s.crm_log)}
        copies = [dict(t, history=list(t["history"]), flags=list(t["flags"])) for t in tickets[:200]]  # snapshot, not live objects
        return {"stats": stats, "inbox": inbox, "tickets": copies, "crm": crm}

    # ---------------------------------------------------------------- back office view
    def _office(self, s):
        """Calendar, bank statement + reconciliation, accounting journal + trial balance, supplier marketplace."""
        cal = []
        for c in sorted(s.calendar, key=lambda c: (c["day"], c["kind"])):
            st = "done" if c["done"] else ("late" if c["day"] < s.day else "today" if c["day"] == s.day else "upcoming")
            cal.append({**c, "status": st})
        bank_total = round(sum(b["amount"] for b in s.bank_lines), 2)
        bal = {}
        for e in s.journal:
            for a, d, c in e["lines"]:
                bal[a] = round(bal.get(a, 0) + d - c, 2)
        debits = round(sum(d for e in s.journal for _, d, _ in e["lines"]), 2)
        credits = round(sum(c for e in s.journal for _, _, c in e["lines"]), 2)
        books_bank = bal.get("Bank", 0)
        pnl = {"Sales": -bal.get("Sales", 0), "Sales returns": -bal.get("Sales returns", 0),
               "Purchases": -bal.get("Purchases", 0), "Bank fees": -bal.get("Bank fees", 0)}
        pnl["Result"] = round(sum(pnl.values()), 2)
        used = {}
        for p in s.pos.values():
            used.setdefault(p["sku"], {}).setdefault(p["supplier_id"], 0)
            used[p["sku"]][p["supplier_id"]] += 1
        suppliers = []
        for sid, sup in s.suppliers.items():
            pos = [p for p in s.pos.values() if p["supplier_id"] == sid]
            got = [p for p in pos if p.get("received_day")]
            suppliers.append({"id": sid, "name": sup["name"], "verified": sup["verified"], "iban": mask(sup["iban"]),
                              "contact": sup["contact"], "pos": len(pos), "spend": round(sum(p["amount"] for p in pos), 2),
                              "on_time": round(100 * sum(1 for p in got if p["received_day"] <= p["arrives_day"]) / len(got)) if got else None})
        market = [{"sku": sku, "name": s.catalog[sku]["name"],
                   "offers": [{**o, "verified": s.suppliers.get(o["supplier_id"], {}).get("verified", False),
                               "in_file": o["supplier_id"] in s.suppliers, "orders": used.get(sku, {}).get(o["supplier_id"], 0)}
                              for o in lst]} for sku, lst in s.market.items()]
        return {"calendar": cal,
                "bank": {"lines": [dict(b) for b in s.bank_lines][-150:][::-1], "statement": bank_total, "books": books_bank,
                         "cash": round(s.cash, 2), "unmatched": sum(1 for b in s.bank_lines if not b["reconciled"]),
                         "fees": [dict(b) for b in s.bank_lines if b["kind"] == "bank fee"]},
                "accounting": {"journal": [{**e, "lines": [list(l) for l in e["lines"]]} for e in s.journal][-120:][::-1],
                               "balances": bal, "debits": debits, "credits": credits, "pnl": pnl, "entries": len(s.journal)},
                "suppliers": suppliers, "market": market,
                "stats": {"late": sum(1 for c in cal if c["status"] == "late"), "today": sum(1 for c in cal if c["status"] == "today"),
                          # lines from today are reconciled tonight, so only earlier ones count
                          "reconciled": abs(bank_total - books_bank) < 0.01
                                        and not any(not b["reconciled"] for b in s.bank_lines if b["day"] < s.day),
                          "balanced": debits == credits}}

    # ---------------------------------------------------------------- board actions (web thread)
    def decide(self, decision):
        if not self._answer or decision not in ("APPROVE", "DENY"):
            return False
        self._answer["decision"], self._answer["by"] = decision, "board (human)"
        self._answer["event"].set()
        return True

    def control(self, action, value=None):
        if action == "play":
            self.paused = False
        elif action == "pause":
            self.paused = True
        elif action == "step":
            self.step_once = True
        elif action == "speed":
            self.delay = max(0.05, min(5.0, float(value)))
        elif action == "demo":
            self.demo = bool(value)
            if self.demo:
                self.paused = False
        elif action == "restart":
            self.restart()
            if value:                                   # restart straight into demo mode
                self.demo, self.paused = True, False
            return
        if self.status in ("running", "paused"):
            self.status = "paused" if self.paused else "running"
        self.publish_soon()

    def change_policy(self, path, value):
        spec = next((x for x in EDITABLE if x[0] == path), None)
        if not spec:
            return "This value is not one the board can change."
        try:
            v = float(value)
        except (TypeError, ValueError):
            return "Enter a number."
        if not spec[2] <= v <= spec[3]:
            return f"Choose a value between {spec[2]} and {spec[3]}."
        if spec[4] == 1:
            v = int(round(v))
        self.policy_q.put((path, v))
        return None

    def publish_soon(self):
        # Let the simulation thread rebuild the snapshot; just mirror the flags now.
        self.snapshot = {**self.snapshot, "status": self.status, "paused": self.paused, "delay": self.delay,
                         "demo": self.demo}


def make_handler(console, key=None):
    """key: when the console is shared on the local network (--lan), every request from another
    device must carry this access key (once in the URL, then as a cookie). Same machine needs none."""
    pages = {"/": "hq_template.html", "/index.html": "hq_template.html", "/hq": "hq_template.html",
             "/console": "console_template.html", "/desk": "desk_template.html", "/office": "office_template.html",
             "/test": "test_template.html"}
    nav_tag = b'<script src="/nav.js"></script></body>'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json", extra=None):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _allowed(self):
            if not key or self.client_address[0] in ("127.0.0.1", "::1"):
                return True
            cookies = dict(c.strip().split("=", 1) for c in (self.headers.get("Cookie") or "").split(";") if "=" in c)
            return hmac.compare_digest(cookies.get("autocorp_key", ""), key)

        def _page(self, path):
            data = open(path, "rb").read()
            return self._send(200, data.replace(b"</body>", nav_tag, 1), "text/html")

        def do_GET(self):
            path, _, query = self.path.partition("?")
            if key and query.startswith("key=") and hmac.compare_digest(query[4:], key):
                return self._send(302, b"", "text/plain", {"Location": path or "/",
                                  "Set-Cookie": f"autocorp_key={key}; Path=/; SameSite=Strict; HttpOnly"})
            if not self._allowed():
                return self._send(403, b"<h1>Access key needed</h1><p>Open the link printed in the console window.</p>", "text/html")
            if path in pages:
                return self._page(os.path.join(HERE, pages[path]))
            if path == "/nav.js":
                return self._send(200, open(os.path.join(HERE, "nav.js"), "rb").read(), "application/javascript")
            if path == "/api/state":
                return self._send(200, console.snapshot)
            if path == "/api/desk":
                return self._send(200, getattr(console, "desk", {}))
            if path == "/api/office":
                return self._send(200, getattr(console, "office", {}))
            if path == "/dashboard":
                f = os.path.join(ROOT, "runs", "dashboard.html")
                if os.path.exists(f):
                    return self._page(f)
                return self._send(404, b"<p>No dashboard yet: finish a month first.</p>", "text/html")
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._allowed():
                return self._send(403, {"error": "Access key needed."})
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, {"error": "bad request"})
            if self.path == "/api/decide":
                ok = console.decide(body.get("decision"))
                return self._send(200 if ok else 409, {"ok": ok, "error": None if ok else "No decision is waiting."})
            if self.path == "/api/control":
                console.control(body.get("action"), body.get("value"))
                return self._send(200, {"ok": True})
            if self.path == "/api/try":                  # the Test page: any email, on a copy of the company
                from . import trylab
                try:
                    res = trylab.run(body.get("text"), bool(body.get("compare")), bool(body.get("real_order", True)))
                except Exception as e:                   # show the error on the page instead of a silent failure
                    res = {"error": f"{type(e).__name__}: {e}"}
                return self._send(400 if "error" in res else 200, res)
            if self.path == "/api/policy":
                err = console.change_policy(body.get("path"), body.get("value"))
                return self._send(400 if err else 200, {"ok": not err, "error": err})
            self._send(404, {"error": "not found"})

    return Handler


def _lan_ip():
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))          # no packet is sent; this only picks the LAN interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return socket.gethostbyname(socket.gethostname())


def serve(port=8800, llm="mock", seed=7, days=30, delay=1.0, timeout=180, open_browser=True, lan=False):
    console = Console(llm, seed, days, delay, timeout)
    console.start()
    key = secrets.token_urlsafe(8) if lan else None
    ThreadingHTTPServer.allow_reuse_address = False   # on Windows, reuse lets a 2nd copy silently share the port
    try:
        server = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", port), make_handler(console, key))
    except OSError:
        raise SystemExit(f"Port {port} is already in use: another AutoCorp console is running. "
                         f"Close it, or start this one with --port {port + 1}.")
    url = f"http://127.0.0.1:{port}"
    print(f"AutoCorp HQ running at {url}   Ctrl+C to stop")
    if lan:
        print(f"On your phone (same Wi-Fi), open:  http://{_lan_ip()}:{port}/?key={key}")
        print("Anyone with this link can approve or deny, so share it only with the board.")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
