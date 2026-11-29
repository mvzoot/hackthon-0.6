"""Message bus: how agents ask each other for things. Every handoff is logged."""


class Bus:
    def __init__(self, gateway):
        self.gw = gateway
        self.agents = {}

    def register(self, agent):
        self.agents[agent.name] = agent

    def ask(self, frm, to, kind, payload):
        ref = payload.get("ref_id") or payload.get("order_id") or payload.get("invoice_id") or payload.get("sku")
        self.gw.note(frm, "handoff", to=to, kind=kind, ref_id=ref)
        return self.agents[to].handle(kind, payload)
