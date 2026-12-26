"""Prepares a ServiceNow developer instance for the demo, and plays the IT team there.

    python -m standins.instance setup              add the invented people, groups and memberships
    python -m standins.instance work SCTASK0010001 do what one ticket says, then close it
    python -m standins.instance skip SCTASK0010001 close the ticket without doing the work

It uses SERVICENOW_URL and an administrator login in SERVICENOW_ADMIN_USERNAME and SERVICENOW_ADMIN_PASSWORD. The
appliance never gets that login. Everything it changes is one of the invented people or a "Larkfield" group.
"""
import os
import re
import sys

import httpx

from .company import CONTRACTOR, GROUPS, STAFF, memberships

INVENTED = {w[0]: w[1] for w in [*STAFF, CONTRACTOR]} | {"30010": "Maya Flores"}


class Instance:
    def __init__(self, http: httpx.Client):
        self.http = http

    def call(self, method: str, path: str, **kwargs):
        reply = self.http.request(method, f"/api/now/table/{path}", headers={"Accept": "application/json"}, **kwargs)
        if method == "DELETE" and reply.status_code == 204:
            return None
        if reply.status_code not in (200, 201) or "json" not in reply.headers.get("content-type", ""):
            raise SystemExit(f"ServiceNow answered {reply.status_code} for {method} {path.split('/')[0]}. If the instance is asleep, wake it at developer.servicenow.com.")
        return reply.json()["result"]

    def find(self, table: str, **match) -> dict | None:
        query = "^".join(f"{k.replace('__', '.')}={v}" for k, v in match.items())
        rows = self.call("GET", table, params={"sysparm_query": query, "sysparm_limit": "2", "sysparm_fields": ",".join(["sys_id", *(k.replace("__", ".") for k in match), *(["description"] if table == "sc_task" else [])])})
        # ServiceNow ignores a condition it doesn't understand, so check what came back.
        return next((r for r in rows if all(r[k.replace("__", ".")] == v for k, v in match.items())), None)

    def user(self, worker_id: str) -> str:
        first, last = INVENTED[worker_id].split(" ", 1)
        wanted = {"first_name": first, "last_name": last, "active": "true"}
        if found := self.find("sys_user", employee_number=worker_id):
            self.call("PATCH", f"sys_user/{found['sys_id']}", json=wanted)
            return found["sys_id"]
        return self.call("POST", "sys_user", json={**wanted, "user_name": f"larkfield.{worker_id.lower()}", "employee_number": worker_id})["sys_id"]

    def group(self, name: str) -> str:
        found = self.find("sys_user_group", name=name)
        return found["sys_id"] if found else self.call("POST", "sys_user_group", json={"name": name, "description": "Appliance demo, invented"})["sys_id"]

    def member(self, worker_id: str, group: str, wanted: bool) -> None:
        found = self.find("sys_user_grmember", user__employee_number=worker_id, group__name=group)
        if wanted and not found:
            self.call("POST", "sys_user_grmember", json={"user": self.user(worker_id), "group": self.group(group)})
        elif found and not wanted:
            self.call("DELETE", f"sys_user_grmember/{found['sys_id']}")

    def setup(self) -> None:
        for name in GROUPS.values():
            self.group(name)
        start = memberships()
        for worker_id in INVENTED:
            if worker_id in start:
                self.user(worker_id)
            elif found := self.find("sys_user", employee_number=worker_id):  # Maya hasn't joined yet
                self.call("DELETE", f"sys_user/{found['sys_id']}")
                continue
            for key, name in GROUPS.items():
                if worker_id in start:
                    self.member(worker_id, name, key in start[worker_id])

    def close(self, number: str, do_the_work: bool) -> None:
        task = self.find("sc_task", number=number)
        text = dict(re.findall(r"^(Worker ID|Action|Group): (.+?)\r?$", task["description"], re.M)) if task else {}
        worker, action, group = text.get("Worker ID"), text.get("Action"), text.get("Group")
        if worker not in INVENTED or (group and group not in GROUPS.values()):
            raise SystemExit(f"{number} isn't one of this demo's tickets.")
        if do_the_work and action in ("Add to group", "Remove from group"):
            self.member(worker, group, action == "Add to group")
        elif do_the_work and action == "Close account":
            for name in GROUPS.values():
                self.member(worker, name, False)
            if found := self.find("sys_user", employee_number=worker):
                self.call("PATCH", f"sys_user/{found['sys_id']}", json={"active": "false"})
        self.call("PATCH", f"sc_task/{task['sys_id']}", json={"state": "3"})


def main() -> int:
    args = sys.argv[1:]
    if not (args == ["setup"] or (len(args) == 2 and args[0] in ("work", "skip"))):
        print(__doc__, file=sys.stderr)
        return 2
    env = {n: os.environ.get(n, "") for n in ("SERVICENOW_URL", "SERVICENOW_ADMIN_USERNAME", "SERVICENOW_ADMIN_PASSWORD")}
    if missing := [n for n, v in env.items() if not v]:
        print(f"Set {', '.join(missing)} first.", file=sys.stderr)
        return 2
    url, user, password = env.values()
    if not url.startswith("https://"):
        print("SERVICENOW_URL must be an https address.", file=sys.stderr)
        return 2
    instance = Instance(httpx.Client(base_url=url, auth=(user, password), timeout=60))
    instance.setup() if args[0] == "setup" else instance.close(args[1], args[0] == "work")
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
