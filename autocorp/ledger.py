"""Append-only ledger (JSONL) with a hash chain: editing any past line breaks the chain."""
import hashlib
import json
import os


class Ledger:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        open(path, "w", encoding="utf-8").close()  # fresh ledger for each run
        self.prev_hash = "GENESIS"
        self.count = 0
        self.entries = []  # in-memory copy for fast lookups (approvals, history)

    def write(self, **entry):
        entry = {"id": self.count, **entry, "prev_hash": self.prev_hash}
        body = json.dumps(entry, sort_keys=True, ensure_ascii=False)
        entry["hash"] = hashlib.sha256(body.encode()).hexdigest()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.prev_hash = entry["hash"]
        self.count += 1
        self.entries.append(entry)
        return entry

    def find(self, **match):
        return [e for e in self.entries if all(e.get(k) == v for k, v in match.items())]

    @staticmethod
    def verify(path):
        """Recompute the chain. Returns (ok, first_bad_line)."""
        prev = "GENESIS"
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f):
                e = json.loads(line)
                h = e.pop("hash")
                if e["prev_hash"] != prev:
                    return False, n
                body = json.dumps(e, sort_keys=True, ensure_ascii=False)
                if hashlib.sha256(body.encode()).hexdigest() != h:
                    return False, n
                prev = h
        return True, None
