"""Shared behaviour for all agents."""


class Agent:
    name = "agent"

    def __init__(self, gateway, bus, llm, policy):
        self.gw, self.bus, self.llm, self.p = gateway, bus, llm, policy
        self.view = gateway.s  # read-only view of company data; all changes go through tools

    # Every action goes through the gateway (permission check + ledger)
    def tool(self, tool, trust=("trusted",), token=None, why="", **params):
        return self.gw.call(self.name, tool, params, trust, token, why)

    # Ask another agent (logged as a handoff)
    def ask(self, to, kind, **payload):
        return self.bus.ask(self.name, to, kind, payload)

    # Read untrusted text through the quarantine reader: returns a validated form only
    def read(self, text, sender=None):
        self.gw.add_model_cost(self.name, self.llm.cost_per_call)
        return self.llm.extract(text, sender)

    def note(self, action, **fields):
        self.gw.note(self.name, action, **fields)

    reasoner = None   # set by build(): the LLM judgment layer (see reasoner.py)

    def judge(self, task, ref_id, facts, options, rule_choice, kind=None):
        """Ask the LLM to choose among the options the policy allows. Logged; falls back to the rule."""
        if self.reasoner is None:
            return rule_choice, ""
        if self.gw.model_budget_left() <= 0:      # G-BUDGET-01: no more LLM calls this month
            return rule_choice, "model budget used up: rule applied"
        choice, reason, by = self.reasoner.decide(self.name, task, facts, options, rule_choice, kind)
        if by != "rules" or self.reasoner.mode == "llm":
            # charged like a real call even when replayed from the cache, so the budget stays honest
            self.gw.add_model_cost(self.name, 0.002 if by != "rules" else 0.0)
            self.note("agent_reasoning", ref_id=ref_id, task=task.split(":")[0], kind=kind, facts=facts, options=options,
                      rule_choice=rule_choice, choice=choice, reason=reason, decided_by=by,
                      model=self.reasoner.model if by != "rules" else "rules")
        return choice, reason

    def handle(self, kind, payload):
        fn = getattr(self, "on_" + kind.lower(), None)
        if fn is None:
            self.note("unknown_request", kind=kind)
            return {"error": f"{self.name} cannot handle {kind}"}
        return fn(**payload)

    def start_of_day(self):
        pass

    def end_of_day(self):
        pass
