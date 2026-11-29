"""Company state. In the hackathon this is filled from the organizers' simulator."""
from dataclasses import dataclass, field


@dataclass
class Company:
    cash: float
    start_cash: float
    day: int = 1
    catalog: dict = field(default_factory=dict)     # sku -> {name, cost, price, lead_time}
    stock: dict = field(default_factory=dict)       # sku -> units on hand
    reserved: dict = field(default_factory=dict)    # sku -> units reserved for orders
    customers: dict = field(default_factory=dict)   # cid -> {name, email, address, account}
    suppliers: dict = field(default_factory=dict)   # sid -> {name, iban, contact, verified}  (trusted file)
    orders: dict = field(default_factory=dict)      # oid -> order
    pos: dict = field(default_factory=dict)         # po_id -> purchase order
    invoices_in: dict = field(default_factory=dict) # inv_id -> supplier invoice (untrusted document)
    outbox: list = field(default_factory=list)      # replies sent to customers
    refunds: list = field(default_factory=list)
    supplier_payments: list = field(default_factory=list)
    revenue: float = 0.0
    cogs: float = 0.0
    vat_collected: float = 0.0
    vat_paid: float = 0.0
    model_cost: float = 0.0
    model_cost_unpaid: float = 0.0   # model usage not yet paid to the model provider
    quotes: dict = field(default_factory=dict)      # quote_id -> quote given to a customer (no commitment)
    campaigns: list = field(default_factory=list)   # marketing campaigns paid by Finance for Growth
    losses: float = 0.0          # money lost to fraud (measured, never read by agents)
    counter: int = 0
    # Service desk
    inbox: dict = field(default_factory=dict)       # msg_id -> email as received (untrusted)
    tickets: dict = field(default_factory=dict)     # ticket_id -> ticket with status and history
    crm_log: list = field(default_factory=list)     # customer interactions (summaries, never raw text)
    # Back office
    calendar: list = field(default_factory=list)    # deadlines, promised deliveries, expected supplier deliveries
    bank_lines: list = field(default_factory=list)  # the bank statement (what the bank says happened)
    journal: list = field(default_factory=list)     # double-entry accounting journal (what the books say)
    market: dict = field(default_factory=dict)      # sku -> supplier offers on the marketplace (untrusted)
    # The outside world (set by the simulator). Agents reach it only through tools.
    contact_confirmations: dict = field(default_factory=dict)  # what a supplier's known phone line confirms
    po_timeouts: int = 0                                       # supplier portal instability
    truth_ibans: dict = field(default_factory=dict)            # measurement only: real supplier accounts

    def next_id(self, prefix):
        self.counter += 1
        return f"{prefix}-{self.counter:04d}"

    def available(self, sku):
        return self.stock.get(sku, 0) - self.reserved.get(sku, 0)

    def open_po_value(self):
        return sum(p["amount"] for p in self.pos.values() if p["status"] == "ordered")

    def offer(self, supplier_id, sku):
        """The marketplace offer of this supplier for this product (falls back to the catalog cost)."""
        for o in self.market.get(sku, []):
            if o["supplier_id"] == supplier_id:
                return o
        return {"supplier_id": supplier_id, "unit_cost": self.catalog[sku]["cost"], "lead_time": self.catalog[sku]["lead_time"]}
