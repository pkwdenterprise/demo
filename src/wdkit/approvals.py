"""Nothing is written without a second person. Approving runs the handler registered for that kind."""
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from .authz import AccessPolicy, Denied, Principal


class Conflict(Exception):
    pass


class Approvals:
    def __init__(self, store, audit, policy: AccessPolicy):
        self.store, self.audit, self.policy = store, audit, policy
        self.handlers: dict[str, Callable[[dict], dict]] = {}
        store.execute(
            """CREATE TABLE IF NOT EXISTS approval (
                 id TEXT PRIMARY KEY, kind TEXT, dedupe_key TEXT, title TEXT, payload TEXT, status TEXT,
                 requested_by TEXT, requested_at TEXT, decided_by TEXT, decided_at TEXT, result TEXT)"""
        )

    def propose(self, who: Principal, kind: str, key: str, title: str, payload: dict) -> dict:
        self.policy.require(who, f"propose.{kind}")
        if kind not in self.handlers:
            raise ValueError(f"no handler for {kind}")
        existing = self.store.one(
            "SELECT id FROM approval WHERE kind=? AND dedupe_key=? AND status IN ('pending','running','done')", (kind, key)
        )
        if existing:
            return self.get(existing["id"])
        approval_id = "APR-" + uuid.uuid4().hex[:8].upper()
        self.store.execute(
            "INSERT INTO approval VALUES (?,?,?,?,?,'pending',?,?,NULL,NULL,NULL)",
            (approval_id, kind, key, title, json.dumps(payload), who.id, _now()),
        )
        self.audit.record(who.id, f"propose.{kind}", "pending", approval=approval_id, title=title)
        return self.get(approval_id)

    def decide(self, who: Principal, approval_id: str, approve: bool) -> dict:
        item = self.get(approval_id)
        self.policy.require(who, f"approve.{item['kind']}")
        if item["requested_by"] == who.id:
            raise Denied("You can't decide on your own request. A second person must review it.")
        # Claim the row first so two clicks can never run the handler twice.
        claimed = self.store.execute(
            "UPDATE approval SET status=?, decided_by=?, decided_at=? WHERE id=? AND status='pending'",
            ("running" if approve else "rejected", who.id, _now(), approval_id),
        )
        if not claimed:
            raise Conflict(f"{approval_id} was already decided.")
        if approve:
            try:
                status, result = "done", self.handlers[item["kind"]](item["payload"])
            except Exception as exc:
                status, result = "failed", {"message": f"The action failed: {exc}"}
            self.store.execute(
                "UPDATE approval SET status=?, result=? WHERE id=?", (status, json.dumps(result), approval_id)
            )
        final = self.get(approval_id)
        self.audit.record(who.id, f"approve.{item['kind']}", final["status"], approval=approval_id, result=final["result"])
        return final

    def clear(self) -> None:
        self.store.execute("DELETE FROM approval")

    def get(self, approval_id: str) -> dict:
        row = self.store.one("SELECT * FROM approval WHERE id=?", (approval_id,))
        if not row:
            raise KeyError(approval_id)
        return _decode(row)

    def list(self) -> list[dict]:
        return [_decode(r) for r in self.store.query("SELECT * FROM approval ORDER BY requested_at DESC, rowid DESC")]


def _decode(row: dict) -> dict:
    return {**row, "payload": json.loads(row["payload"]), "result": json.loads(row["result"]) if row["result"] else None}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
