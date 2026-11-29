"""The human board. It can only approve or deny an escalation packet (or change policy).

- auto mode (default): follows the packet's recommendation, so runs are reproducible.
- interactive mode (--board ask): a human types A or D in the terminal."""


class Board:
    def __init__(self, mode="auto"):
        self.mode = mode
        self.packets = []

    def decide(self, packet):
        self.packets.append(packet)
        if self.mode == "ask":
            print("\n=== ESCALATION #{n}/5 ===".format(**packet))
            for k in ("agent", "action", "ref_id", "amount", "risk", "evidence", "recommendation", "rule"):
                print(f"  {k:15} {packet[k]}")
            answer = input("  Approve or Deny? [A/D, empty = default DENY] ").strip().upper()
            return "APPROVE" if answer == "A" else "DENY"
        return "APPROVE" if packet["recommendation"] == "APPROVE" else "DENY"
