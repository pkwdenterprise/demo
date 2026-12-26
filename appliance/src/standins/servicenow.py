"""A stand-in for a ServiceNow instance, for tests and for a demo without one.

It answers the parts of ServiceNow's Table API that the appliance uses, in the same shapes. The page at / plays
the IT team: it can do the work and close a ticket, or close the ticket without doing the work.
"""
import base64
import re
import secrets
import threading
from datetime import UTC, datetime
from html import escape

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from .company import CONTRACTOR, GROUPS, STAFF, memberships
from .workday import PAGE

LOGIN = ("appliance.demo", "servicenow-demo-only")
READ, WRITE = {"sys_user", "sys_user_group", "sys_user_grmember", "sc_task"}, {"sc_task"}


def new_id() -> str:
    return secrets.token_hex(16)


class Instance:
    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.groups = {name: new_id() for name in GROUPS.values()}
            self.users = {w[0]: {"sys_id": new_id(), "employee_number": w[0], "name": w[1], "active": "true"} for w in [*STAFF, CONTRACTOR]}
            self.members = {i: {GROUPS[g] for g in groups} for i, groups in memberships().items()}
            self.tasks: list[dict] = []

    def rows(self, table: str) -> list[dict]:
        if table == "sys_user":
            return list(self.users.values())
        if table == "sys_user_group":
            return [{"sys_id": i, "name": n} for n, i in self.groups.items()]
        if table == "sys_user_grmember":
            return [{"sys_id": f"{u}{self.groups.get(g, '')}", "user.employee_number": u, "group.name": g, "user.active": self.users.get(u, {}).get("active", "")} for u, held in self.members.items() for g in sorted(held)]
        return self.tasks

    def create_task(self, body: dict) -> dict:
        with self.lock:
            task = {"sys_id": new_id(), "number": f"SCTASK{10001 + len(self.tasks):07d}", "state": "1", "active": "true",
                    "sys_created_on": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"), **{k: str(v) for k, v in body.items()}}
            self.tasks.append(task)
            return task

    def close(self, number: str, do_the_work: bool) -> bool:
        with self.lock:
            task = next((t for t in self.tasks if t["number"] == number and t["active"] == "true"), None)
            if not task:
                return False
            if do_the_work:
                self._do(task["description"])
            task.update(state="3", active="false")
            return True

    def _do(self, text: str) -> None:
        """Follows the ticket the way a person would, from its worker ID, action and group."""
        found = dict(re.findall(r"^(Worker ID|Worker|Action|Group): (.+)$", text, re.M))
        worker, action = found.get("Worker ID"), found.get("Action")
        if action == "Add to group":
            self.users.setdefault(worker, {"sys_id": new_id(), "employee_number": worker, "name": found["Worker"], "active": "true"})
            self.members.setdefault(worker, set()).add(found["Group"])
        elif action == "Remove from group":
            self.members.get(worker, set()).discard(found["Group"])
        elif action == "Close account":
            self.members[worker] = set()
            if worker in self.users:
                self.users[worker]["active"] = "false"


def create_app(instance: Instance | None = None) -> FastAPI:
    app = FastAPI(title="ServiceNow stand-in (simulated)", docs_url=None, redoc_url=None)
    app.state.instance = sn = instance or Instance()
    expected = "Basic " + base64.b64encode(":".join(LOGIN).encode()).decode()

    def refuse(status: int, message: str):
        return JSONResponse({"error": {"message": message, "detail": ""}, "status": "failure"}, status)

    @app.api_route("/api/now/table/{table}", methods=["GET", "POST"])
    async def table_api(table: str, request: Request):
        if request.headers.get("authorization") != expected:
            return refuse(401, "User Not Authenticated")
        if table not in (READ if request.method == "GET" else WRITE):
            return refuse(403, "Operation Failed")
        only = [f for f in request.query_params.get("sysparm_fields", "").split(",") if f]
        pick = lambda row: {f: row.get(f, "") for f in only} if only else row  # noqa: E731
        if request.method == "POST":
            return JSONResponse({"result": pick(sn.create_task(await request.json()))}, 201)
        tests = [t.split("=", 1) for t in request.query_params.get("sysparm_query", "").split("^") if "=" in t]
        rows = [r for r in sn.rows(table) if all(str(r.get(k, "")) == v for k, v in tests)]
        return {"result": [pick(r) for r in rows[: int(request.query_params.get("sysparm_limit", "10000"))]]}

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/", response_class=HTMLResponse)
    def page(note: str = ""):
        def buttons(t):
            if t["active"] != "true":
                return "Closed"
            return "".join(f'<form method="post" action="/demo/{t["number"]}/{k}"><button>{label}</button></form>' for k, label in (("done", "Do the work and close"), ("skip", "Close without doing it")))
        rows = "".join(f"<tr><td>{t['number']}<td><b>{escape(t['short_description'])}</b><br>{escape(t['description']).replace(chr(10), '<br>')}<td>{buttons(t)}" for t in reversed(sn.tasks))
        return PAGE.format(title="ServiceNow stand-in", intro="This plays the IT team. Closing a ticket without doing the work shows what the appliance catches.", note=escape(note), buttons="",
                           table=f"<table><tr><th>Ticket<th>Request<th>What happens</tr>{rows or '<tr><td colspan=3>No tickets yet.'}</table>")

    @app.post("/demo/reset")
    def reset():
        sn.reset()
        return RedirectResponse("/", 303)

    @app.post("/demo/{number}/{how}")
    def close(number: str, how: str):
        if how not in ("done", "skip") or not sn.close(number, how == "done"):
            return Response(status_code=404)
        return RedirectResponse("/", 303)

    return app


app = create_app()
