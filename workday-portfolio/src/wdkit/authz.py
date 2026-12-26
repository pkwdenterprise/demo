"""Deny-by-default access control, evaluated before any data is read."""
from dataclasses import dataclass

import yaml


class Denied(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Principal:
    id: str
    name: str
    role: str
    title: str


class AccessPolicy:
    def __init__(self, config: dict):
        self.roles = config["roles"]
        self.principals = {
            p["id"]: Principal(p["id"], p["name"], p["role"], p["title"]) for p in config["personas"]
        }

    @classmethod
    def load(cls, path) -> "AccessPolicy":
        return cls(yaml.safe_load(path.read_text()))

    def principal(self, principal_id: str | None) -> Principal:
        if principal_id not in self.principals:
            raise Denied("Unknown user.")
        return self.principals[principal_id]

    def can(self, who: Principal, action: str) -> bool:
        return action in self.roles.get(who.role, {}).get("actions", [])

    def require(self, who: Principal, action: str) -> None:
        if not self.can(who, action):
            raise Denied(f"{who.name} ({who.title}) does not have the '{action}' permission.")

    def fields(self, who: Principal) -> set[str]:
        return set(self.roles.get(who.role, {}).get("report_fields", []))

    def scope(self, who: Principal) -> str:
        return self.roles.get(who.role, {}).get("scope", "none")


def visible_workers(store, policy: AccessPolicy, who: Principal) -> set[str]:
    """The worker IDs this person may see: everyone, their reporting line, themselves, or nobody."""
    scope = policy.scope(who)
    if scope == "all":
        return {r["worker_id"] for r in store.query("SELECT worker_id FROM worker")}
    if scope == "reports":
        rows = store.query(
            """WITH RECURSIVE line(id) AS (
                 SELECT ? UNION SELECT w.worker_id FROM worker w JOIN line ON w.manager_id = line.id)
               SELECT id FROM line""",
            (who.id,),
        )
        return {r["id"] for r in rows}
    return {who.id} if scope == "self" else set()
