"""Nothing is written without a second person. Approving runs the handler registered for that kind."""
import json
import uuid
from collections.abc import Callable, Iterable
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
        have = {c["name"] for c in store.query("PRAGMA table_info(approval)")}
        for column in ("affects", "archived_at"):  # added later, so an existing file may lack them
            if column not in have:
                store.execute(f"ALTER TABLE approval ADD COLUMN {column} TEXT")

    def propose(self, who: Principal, kind: str, key: str, title: str, payload: dict, affects: Iterable[str] = ()) -> dict:
        """`affects` lists the workers who gain or lose something. None of them may approve it."""
        self.policy.require(who, f"propose.{kind}")
        if kind not in self.handlers:
            raise ValueError(f"no handler for {kind}")
        item = {"kind": kind, "requested_by": who.id, "affects": sorted(set(affects))}
        if not any(self.may_decide(p, item) for p in self.policy.principals.values()):
            raise Conflict("Nobody is left to approve this. The only people who could are the requester or are affected by it.")
        existing = self.store.one(
            "SELECT id FROM approval WHERE kind=? AND dedupe_key=? AND status IN ('pending','running','done') AND archived_at IS NULL", (kind, key)
        )
        if existing:
            return self.get(existing["id"])
        approval_id = "APR-" + uuid.uuid4().hex[:8].upper()
        self.store.execute(
            """INSERT INTO approval (id, kind, dedupe_key, title, payload, status, requested_by, requested_at, affects)
               VALUES (?,?,?,?,?,'pending',?,?,?)""",
            (approval_id, kind, key, title, json.dumps(payload), who.id, _now(), json.dumps(item["affects"])),
        )
        self.audit.record(who.id, f"propose.{kind}", "pending", approval=approval_id, title=title)
        return self.get(approval_id)

    def may_decide(self, who: Principal, item: dict) -> bool:
        return self.policy.can(who, f"approve.{item['kind']}") and who.id != item["requested_by"] and who.id not in item["affects"]

    def decide(self, who: Principal, approval_id: str, approve: bool) -> dict:
        item = self.get(approval_id)
        self.policy.require(who, f"approve.{item['kind']}")
        if item["requested_by"] == who.id:
            raise Denied("You can't decide on your own request. A second person must review it.")
        if not self.may_decide(who, item):
            raise Denied("This request affects you, so someone else must decide.")
        # Claim the row first so two clicks can never run the handler twice.
        claimed = self.store.execute(
            "UPDATE approval SET status=?, decided_by=?, decided_at=? WHERE id=? AND status='pending' AND archived_at IS NULL",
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
        final = self._find(approval_id)
        self.audit.record(who.id, f"approve.{item['kind']}", final["status"], approval=approval_id, result=final["result"])
        return final

    def archive(self) -> int:
        """Empties the queue without losing it: every request and decision stays in history()."""
        return self.store.execute("UPDATE approval SET archived_at=? WHERE archived_at IS NULL", (_now(),))

    def get(self, approval_id: str) -> dict:
        item = self._find(approval_id)
        if item["archived_at"]:
            raise KeyError(approval_id)
        return item

    def _find(self, approval_id: str) -> dict:
        row = self.store.one("SELECT * FROM approval WHERE id=?", (approval_id,))
        if not row:
            raise KeyError(approval_id)
        return _decode(row)

    def history(self) -> list[dict]:
        return [_decode(r) for r in self.store.query("SELECT * FROM approval ORDER BY requested_at DESC, rowid DESC")]

    def list(self) -> list[dict]:
        return [a for a in self.history() if not a["archived_at"]]


def _decode(row: dict) -> dict:
    return {**row, "payload": json.loads(row["payload"]), "result": json.loads(row["result"]) if row["result"] else None,
            "affects": json.loads(row["affects"] or "[]")}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
