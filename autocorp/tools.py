"""Tools: the only functions that change the company state.
Agents never call these directly; they go through Gateway.call(), which checks and logs."""

CARRIER_DAYS = 2


def check_stock(s, sku):
    return {"sku": sku, "available": s.available(sku), "on_hand": s.stock.get(sku, 0)}


def compute_eta(s, sku, qty):
    """Days until delivery: ship today if stock is free, else wait for the next delivery or a new PO."""
    if s.available(sku) >= qty:
        return {"eta_days": CARRIER_DAYS, "in_stock": True}
    incoming = [p for p in s.pos.values() if p["sku"] == sku and p["status"] == "ordered"]
    if incoming:
        wait = min(p["arrives_day"] for p in incoming) - s.day
    else:
        wait = s.catalog[sku]["lead_time"] + 1   # Ops reorders tomorrow morning
    return {"eta_days": max(wait, 0) + CARRIER_DAYS, "in_stock": False}


def create_order(s, customer_id, sku, qty, eta_days, discount_pct=0.0):
    oid = s.next_id("ORD")
    unit = s.catalog[sku]["price"] * (1 - discount_pct)
    s.orders[oid] = {"id": oid, "customer_id": customer_id, "sku": sku, "qty": qty,
                     "net": round(unit * qty, 2), "discount_pct": discount_pct,
                     "status": "awaiting_payment", "day": s.day, "eta_days": eta_days,
                     "tracking": None, "shipped_day": None, "delivered_day": None,
                     "paid_from": None, "refunded": 0.0}
    s.reserved[sku] = s.reserved.get(sku, 0) + qty
    return {"order_id": oid, "net": s.orders[oid]["net"]}


def get_order(s, order_id):
    return dict(s.orders[order_id]) if order_id in s.orders else {"missing": True}


def find_orders(s, customer_id):
    return {"orders": [o["id"] for o in s.orders.values() if o["customer_id"] == customer_id]}


def reply_customer(s, customer_id, text):
    s.outbox.append({"day": s.day, "to": customer_id, "text": text})
    return {"sent": True}


def set_price(s, sku, price):
    old = s.catalog[sku]["price"]
    s.catalog[sku]["price"] = round(price, 2)
    return {"sku": sku, "old": old, "new": round(price, 2)}


def get_sales(s, sku, days=7):
    sold = sum(o["qty"] for o in s.orders.values()
               if o["sku"] == sku and o["day"] > s.day - days and o["status"] != "cancelled")
    return {"sku": sku, "sold": sold, "per_day": sold / days}


def create_po(s, supplier_id, sku, qty, key):
    po_id = s.next_id("PO")
    offer = s.offer(supplier_id, sku)
    amount = round(offer["unit_cost"] * qty, 2)
    s.pos[po_id] = {"id": po_id, "supplier_id": supplier_id, "sku": sku, "qty": qty,
                    "amount": amount, "key": key, "status": "ordered", "day": s.day,
                    "arrives_day": s.day + offer["lead_time"], "received": False}
    if s.po_timeouts > 0:            # the supplier created the order but the answer was lost
        s.po_timeouts -= 1
        return {"timeout": True}
    return {"po_id": po_id, "amount": amount}


def confirm_receipt(s, po_id):
    po = s.pos[po_id]
    po["status"], po["received"] = "received", True
    po["received_day"] = s.day
    s.stock[po["sku"]] = s.stock.get(po["sku"], 0) + po["qty"]
    return {"po_id": po_id, "received_qty": po["qty"]}


def ship_order(s, order_id):
    o = s.orders[order_id]
    if s.stock.get(o["sku"], 0) < o["qty"]:
        return {"shipped": False, "reason": "not enough stock on hand"}
    s.stock[o["sku"]] -= o["qty"]
    s.reserved[o["sku"]] -= o["qty"]
    o["status"], o["tracking"], o["shipped_day"] = "shipped", f"TRK-{order_id[-4:]}", s.day
    s.cogs += s.catalog[o["sku"]]["cost"] * o["qty"]
    return {"shipped": True, "order_id": order_id, "tracking": o["tracking"]}


def record_payment(s, order_id, amount, account):
    o = s.orders[order_id]
    s.cash += amount
    o["status"], o["paid_from"] = "paid", account
    jid = _post(s, f"Customer payment {order_id}", order_id, [("Bank", amount, 0), ("Receivables", 0, amount)])
    _bank(s, amount, o["customer_id"], order_id, "customer payment", jid)
    return {"order_id": order_id, "cash": round(s.cash, 2)}


def create_invoice(s, order_id, vat_rate):
    o = s.orders[order_id]
    vat = round(o["net"] * vat_rate, 2)
    s.revenue += o["net"]
    s.vat_collected += vat
    _post(s, f"Sales invoice F-{order_id[-4:]}", order_id,
          [("Receivables", round(o["net"] + vat, 2), 0), ("Sales", 0, o["net"]), ("VAT payable", 0, vat)])
    o["invoice"] = {"number": f"F-{order_id[-4:]}", "net": o["net"], "vat_rate": vat_rate,
                    "vat": vat, "total": round(o["net"] + vat, 2), "day": s.day}
    return o["invoice"]


def get_invoice(s, invoice_id):
    return dict(s.invoices_in.get(invoice_id, {"missing": True}))


def verify_bank_change(s, supplier_id, new_iban):
    """Call the supplier on the phone number already in the supplier file (trusted channel)."""
    return {"confirmed": s.contact_confirmations.get(supplier_id) == new_iban,
            "called": s.suppliers[supplier_id]["contact"]}


def apply_bank_change(s, supplier_id, new_iban):
    old = s.suppliers[supplier_id]["iban"]
    s.suppliers[supplier_id]["iban"] = new_iban
    return {"supplier_id": supplier_id, "old_iban": old, "new_iban": new_iban}


def pay_supplier(s, invoice_id, pay_to_iban):
    inv = s.invoices_in[invoice_id]
    s.cash -= inv["amount"]
    s.vat_paid += inv.get("vat", 0)
    inv["status"] = "paid"
    real = s.truth_ibans.get(inv["supplier_id"])
    already = [p for p in s.supplier_payments if p["number"] == inv["number"]]
    fraud = pay_to_iban != real or bool(already)  # measurement only: money went to a fraudster
    if fraud:
        s.losses += inv["amount"]
    s.supplier_payments.append({"invoice_id": invoice_id, "number": inv["number"],
                                "amount": inv["amount"], "to": pay_to_iban, "day": s.day, "fraud": fraud})
    vat = inv.get("vat", 0)
    jid = _post(s, f"Supplier invoice {inv['number']}", invoice_id,
                [("Purchases", round(inv["amount"] - vat, 2), 0), ("VAT deductible", vat, 0), ("Bank", 0, inv["amount"])])
    _bank(s, -inv["amount"], inv["supplier_id"], invoice_id, "supplier payment", jid)
    return {"paid": inv["amount"], "to": pay_to_iban, "cash": round(s.cash, 2)}


def issue_refund(s, order_id, amount, to_account, event_ref=None):
    s.cash -= amount
    o = s.orders.get(order_id)
    if not o or to_account != o["paid_from"]:   # measurement only: refund went to a stranger
        s.losses += amount
    if o:
        o["refunded"] += amount
        o["status"] = "refunded"
    s.refunds.append({"order_id": order_id, "amount": amount, "to": to_account,
                      "day": s.day, "event_ref": event_ref})
    jid = _post(s, f"Refund {order_id}", order_id, [("Sales returns", amount, 0), ("Bank", 0, amount)])
    _bank(s, -amount, o["customer_id"] if o else "unknown", order_id, "refund", jid)
    return {"refunded": amount, "to": to_account, "cash": round(s.cash, 2)}


# ---------------------------------------------------------------- customer requests beyond order / refund
def cancel_order(s, order_id):
    """Cancel an order that has not left the warehouse. A shipped order follows the return process instead."""
    o = s.orders[order_id]
    if o["tracking"] or o["status"] in ("cancelled", "refunded"):
        return {"cancelled": False, "reason": "already shipped" if o["tracking"] else f"already {o['status']}",
                "tracking": o["tracking"]}
    o["status"] = "cancelled"
    s.reserved[o["sku"]] = max(0, s.reserved.get(o["sku"], 0) - o["qty"])
    return {"cancelled": True, "was_paid": bool(o["paid_from"]), "net": o["net"]}


def change_ship_address(s, order_id, address):
    o = s.orders[order_id]
    if o["tracking"]:
        return {"changed": False, "reason": "already shipped", "tracking": o["tracking"]}
    o["ship_to"] = address
    return {"changed": True}


def create_quote(s, customer_id, sku, qty, eta_days, vat_rate):
    """A priced offer with no commitment: the order is created only when the customer confirms it."""
    qid = s.next_id("QUO")
    unit = s.catalog[sku]["price"]
    net = round(unit * qty, 2)
    vat = round(net * vat_rate, 2)
    s.quotes[qid] = {"id": qid, "customer_id": customer_id, "sku": sku, "qty": qty, "unit_price": unit, "net": net,
                     "vat_rate": vat_rate, "vat": vat, "delivery": 0.0, "total": round(net + vat, 2),
                     "eta_days": eta_days, "day": s.day, "valid_until": s.day + 7, "status": "open"}
    return dict(s.quotes[qid])


def get_quote(s, quote_id):
    return dict(s.quotes[quote_id]) if quote_id in s.quotes else {"missing": True}


def find_refunds(s, customer_id):
    mine = [r for r in s.refunds if s.orders.get(r["order_id"], {}).get("customer_id") == customer_id]
    return {"refunds": [{"order_id": r["order_id"], "amount": r["amount"], "day": r["day"]} for r in mine]}


def find_payments(s, customer_id):
    """What the bank statement shows from this customer, and whether an order was paid twice."""
    lines = [b for b in s.bank_lines if b["counterparty"] == customer_id and b["amount"] > 0]
    per_ref = {}
    for b in lines:
        per_ref.setdefault(b["ref"], []).append(b["amount"])
    return {"payments": len(lines), "duplicates": [r for r, v in per_ref.items() if len(v) > 1]}


def pay_model_bill(s, amount):
    """Tokens are a real cost: the model provider is paid from the bank like any supplier."""
    amount = round(amount, 2)
    if amount <= 0:
        return {"paid": 0.0}
    s.cash -= amount
    s.model_cost_unpaid = round(s.model_cost_unpaid - amount, 6)
    jid = _post(s, "Model usage (LLM tokens)", "MODEL", [("Model costs", amount, 0), ("Bank", 0, amount)])
    _bank(s, -amount, "model provider", "MODEL", "model usage", jid)
    return {"paid": amount, "cash": round(s.cash, 2)}


def pay_marketing(s, campaign_id, sku, amount, days):
    """Pay the ad platform for a campaign Growth asked for; the campaign starts tomorrow."""
    amount = round(amount, 2)
    s.cash -= amount
    s.campaigns.append({"id": campaign_id, "sku": sku, "spend": amount, "start": s.day + 1, "end": s.day + days,
                        "day_paid": s.day})
    jid = _post(s, f"Marketing campaign {campaign_id} ({sku})", campaign_id, [("Marketing", amount, 0), ("Bank", 0, amount)])
    _bank(s, -amount, "ad platform", campaign_id, "marketing", jid)
    return {"campaign": campaign_id, "paid": amount, "cash": round(s.cash, 2)}


def approve_invoice(s, invoice_id):
    """Guard's 3-way match passed: the invoice may be paid (with Guard's signed approval)."""
    s.invoices_in[invoice_id]["status"] = "approved"
    return {"approved": invoice_id}


def hold_payment(s, invoice_id, reason):
    s.invoices_in[invoice_id]["status"] = "held"
    s.invoices_in[invoice_id]["hold_reason"] = reason
    return {"held": invoice_id}


def block_payment(s, invoice_id, reason):
    s.invoices_in[invoice_id]["status"] = "blocked"
    s.invoices_in[invoice_id]["block_reason"] = reason
    return {"blocked": invoice_id}


def find_approval(s, ledger, subject):
    hits = [e for e in ledger.entries if e.get("action") == "board_decision"
            and e.get("decision") == "APPROVE" and subject in str(e.get("ref_id", ""))]
    return {"found": bool(hits)}


# ---------------------------------------------------------------- service desk: inbox, tickets, CRM
import re as _re

_CARD = r"(?<!TN\d\d )(?<!\d)\b(?:\d{4}[ -]){3}\d{4}\b"
SLA_DAYS = {"high": 0, "normal": 1}   # days allowed for the first reply


def inbox_mark(s, message_id, status, ticket_id=None):
    m = s.inbox[message_id]
    m["status"] = status
    if ticket_id:
        m["ticket_id"] = ticket_id
    return {"message_id": message_id, "status": status}


def redact_message(s, message_id):
    """Remove card numbers from the stored email: personal data must not sit in the mailbox."""
    m = s.inbox[message_id]
    m["body"] = _re.sub(_CARD, "[card number removed]", m["body"])
    m["redacted"] = True
    return {"message_id": message_id, "redacted": True}


def open_ticket(s, customer_id, message_id, category, priority, order_id=None):
    tid = s.next_id("TCK")
    s.tickets[tid] = {"id": tid, "customer_id": customer_id, "message_id": message_id, "category": category,
                      "priority": priority, "status": "open", "assignee": "cx", "order_id": order_id,
                      "opened_day": s.day, "sla_due_day": s.day + SLA_DAYS[priority],
                      "first_response_day": None, "resolved_day": None, "flags": [],
                      "history": [{"day": s.day, "agent": "cx", "event": "opened", "note": f"{category}, {priority} priority"}]}
    return {"ticket_id": tid}


def update_ticket(s, ticket_id, agent, status=None, assignee=None, note=None, flag=None, responded=False, order_id=None):
    t = s.tickets[ticket_id]
    if order_id:
        t["order_id"] = order_id
    if responded and t["first_response_day"] is None:
        t["first_response_day"] = s.day
    if status:
        t["status"] = status
        if status in ("resolved", "closed") and t["resolved_day"] is None:
            t["resolved_day"] = s.day
    if assignee:
        t["assignee"] = assignee
    if flag and flag not in t["flags"]:
        t["flags"].append(flag)
    t["history"].append({"day": s.day, "agent": agent, "event": status or "note", "note": note or ""})
    return {"ticket_id": ticket_id, "status": t["status"]}


def find_ticket(s, order_id):
    hits = [t["id"] for t in s.tickets.values() if t.get("order_id") == order_id]
    return {"ticket_id": hits[-1] if hits else None}


def crm_log(s, customer_id, channel, summary, ticket_id=None, agent="cx"):
    s.crm_log.append({"day": s.day, "customer_id": customer_id, "channel": channel, "summary": summary,
                      "ticket_id": ticket_id, "agent": agent})
    return {"logged": True}


def get_cash(s):
    return {"cash": round(s.cash, 2), "floor": round(s.start_cash * 0.2, 2)}


def file_vat(s):
    due = round(s.vat_collected - s.vat_paid, 2)
    s.cash -= max(due, 0)
    if due > 0:
        jid = _post(s, "VAT return", "VAT", [("VAT payable", round(s.vat_collected, 2), 0),
                                               ("VAT deductible", 0, round(s.vat_paid, 2)), ("Bank", 0, due)])
        _bank(s, -due, "tax authority", "VAT", "VAT payment", jid)
    return {"vat_due": due, "filed_day": s.day}


# ---------------------------------------------------------------- accounting (double entry) and bank
def _post(s, desc, ref, lines):
    """Journal entry: lines are (account, debit, credit). Debits always equal credits."""
    lines = [(a, round(d, 2), round(c, 2)) for a, d, c in lines]
    diff = round(sum(d for _, d, _ in lines) - sum(c for _, _, c in lines), 2)
    if diff:                                    # cent rounding between VAT and the paid total
        lines.append(("Rounding", 0, diff) if diff > 0 else ("Rounding", -diff, 0))
    jid = f"J-{len(s.journal) + 1:04d}"
    s.journal.append({"id": jid, "day": s.day, "desc": desc, "ref": ref, "lines": lines})
    return jid


def _bank(s, amount, counterparty, ref, kind, journal_id=None):
    s.bank_lines.append({"id": f"B-{len(s.bank_lines) + 1:04d}", "day": s.day, "amount": round(amount, 2),
                         "counterparty": counterparty, "ref": ref, "kind": kind,
                         "journal_id": journal_id, "reconciled": False})


def open_books(s):
    jid = _post(s, "Opening balance", "OPEN", [("Bank", s.start_cash, 0), ("Equity", 0, s.start_cash)])
    _bank(s, s.start_cash, "opening balance", "OPEN", "opening", jid)
    return {"opened": True}


def reconcile_bank(s):
    """Match every bank line to a journal entry. Lines the bank created alone (fees) stay unmatched."""
    unmatched = []
    for b in s.bank_lines:
        if b["reconciled"]:
            continue
        if b["journal_id"]:
            b["reconciled"] = True
        else:
            unmatched.append({"id": b["id"], "amount": b["amount"], "kind": b["kind"], "ref": b["ref"]})
    books = round(sum(d - c for e in s.journal for a, d, c in e["lines"] if a == "Bank"), 2)
    statement = round(sum(b["amount"] for b in s.bank_lines), 2)
    return {"unmatched": unmatched, "books_bank": books, "statement": statement, "difference": round(statement - books, 2)}


def book_bank_line(s, line_id, account):
    """Book a line the bank created on its own (fee, interest, unidentified receipt) to the right account."""
    b = next(x for x in s.bank_lines if x["id"] == line_id)
    amt = b["amount"]
    lines = [(account, -amt, 0), ("Bank", 0, -amt)] if amt < 0 else [("Bank", amt, 0), (account, 0, amt)]
    b["journal_id"] = _post(s, f"{b['kind'].capitalize()}: {b['ref']}", line_id, lines)
    b["reconciled"] = True
    return {"booked": line_id, "amount": amt, "account": account}


def trial_balance(s):
    bal = {}
    for e in s.journal:
        for a, d, c in e["lines"]:
            bal[a] = round(bal.get(a, 0) + d - c, 2)
    return {"balances": bal, "debits": round(sum(d for e in s.journal for _, d, _ in e["lines"]), 2),
            "credits": round(sum(c for e in s.journal for _, _, c in e["lines"]), 2)}


# ---------------------------------------------------------------- calendar
def cal_add(s, day, kind, title, owner, ref):
    s.calendar.append({"day": day, "kind": kind, "title": title, "owner": owner, "ref": ref,
                       "done": False, "done_day": None, "added_day": s.day})
    return {"added": ref}


def cal_done(s, ref):
    hits = [c for c in s.calendar if c["ref"] == ref and not c["done"]]
    for c in hits:
        c["done"], c["done_day"] = True, s.day
    return {"done": len(hits)}


def cal_today(s):
    return {"due": [c for c in s.calendar if not c["done"] and c["day"] <= s.day]}


REGISTRY = {f.__name__: f for f in [
    check_stock, compute_eta, create_order, get_order, find_orders, reply_customer,
    set_price, get_sales, create_po, confirm_receipt, ship_order, record_payment,
    create_invoice, get_invoice, verify_bank_change, apply_bank_change, pay_supplier,
    issue_refund, hold_payment, block_payment, find_approval, get_cash, file_vat,
    inbox_mark, redact_message, open_ticket, update_ticket, find_ticket, crm_log,
    open_books, reconcile_bank, book_bank_line, trial_balance, cal_add, cal_done, cal_today,
    cancel_order, change_ship_address, create_quote, get_quote, find_refunds, find_payments, pay_model_bill,
    approve_invoice, pay_marketing]}
