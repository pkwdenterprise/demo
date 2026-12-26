"""Append-only audit trail. Each entry hashes the one before it, so edits and deletions show."""
import hashlib
import json
from datetime import UTC, datetime

from .privacy import redact


class Audit:
    def __init__(self, store):
        self.store = store
        store.execute(
            """CREATE TABLE IF NOT EXISTS audit (
                 seq INTEGER PRIMARY KEY, at TEXT, actor TEXT, action TEXT, outcome TEXT,
                 detail TEXT, prev TEXT, hash TEXT)"""
        )

    @staticmethod
    def _digest(prev: str, *parts: str) -> str:
        return hashlib.sha256(json.dumps([prev, *parts]).encode()).hexdigest()

    def record(self, actor: str, action: str, outcome: str, **detail) -> None:
        at = datetime.now(UTC).isoformat(timespec="seconds")
        text = redact(json.dumps(detail, sort_keys=True, default=str))
        with self.store.transaction():
            last = self.store.one("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1")
            seq, prev = (last["seq"] + 1, last["hash"]) if last else (1, "")
            digest = self._digest(prev, str(seq), at, actor, action, outcome, text)
            self.store.execute(
                "INSERT INTO audit VALUES (?,?,?,?,?,?,?,?)", (seq, at, actor, action, outcome, text, prev, digest)
            )

    def verify(self) -> dict:
        prev = ""
        rows = self.store.query("SELECT * FROM audit ORDER BY seq")
        for n, r in enumerate(rows, 1):
            digest = self._digest(prev, str(r["seq"]), r["at"], r["actor"], r["action"], r["outcome"], r["detail"])
            if r["seq"] != n or r["prev"] != prev or r["hash"] != digest:
                return {"ok": False, "entries": len(rows), "broken_at": n}
            prev = r["hash"]
        return {"ok": True, "entries": len(rows)}

    def recent(self, limit: int = 100) -> list[dict]:
        return self.store.query(
            "SELECT seq, at, actor, action, outcome, detail, hash FROM audit ORDER BY seq DESC LIMIT ?", (limit,)
        )
