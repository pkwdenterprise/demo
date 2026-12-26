"""The gateway: the only part with logins and outside access. It has no AI and stores no employee data.

In    workers, cut down to the fields in config/fields.yaml, and who is in the groups in config/requests.yaml
Out   tickets written here from fixed templates. The core can't send any text of its own.
"""
import hmac
import re
import threading
from datetime import date, timedelta
from typing import Annotated
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi import Path as InPath
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from wdkit.workday import IncompleteData, WorkdayClient, WorkdayFault

from .servicenow import ServiceNow, ServiceNowError
from .settings import Settings
from .workday import Workday

AHEAD = timedelta(days=30)  # how early a new hire is picked up
WORKER_ID, REQUEST_ID = r"^[A-Za-z0-9]{1,16}$", r"^AP-[0-9A-F]{12}$"
WorkerId = Annotated[str, InPath(pattern=WORKER_ID)]


class Outgoing(BaseModel):
    """Everything the core may say about a ticket. An extra field is refused."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=REQUEST_ID)
    template: str = Field(max_length=40)
    worker_id: str = Field(pattern=WORKER_ID)
    contingent: bool = False
    due: date
    group: str | None = Field(default=None, max_length=40)
    approved_by: str | None = Field(default=None, pattern=WORKER_ID)


def create_app(settings: Settings | None = None, workday_http: httpx.Client | None = None, servicenow_http: httpx.Client | None = None, today=date.today) -> FastAPI:
    s = settings or Settings.from_env()
    workday = Workday(WorkdayClient(s.workday, workday_http or httpx.Client(base_url=s.workday.base_url, timeout=60)))
    servicenow = ServiceNow(servicenow_http or httpx.Client(base_url=s.servicenow_url, auth=(s.servicenow_user, s.servicenow_password), timeout=60), s.requests["table"], s.requests["groups"])
    sending = threading.Lock()

    def core_only(request: Request):
        if not hmac.compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {s.token}".encode()):
            raise HTTPException(401, "Only the core may use the gateway.")

    app = FastAPI(title="Appliance gateway", docs_url=None, redoc_url=None, openapi_url=None)
    guarded = [Depends(core_only)]

    @app.exception_handler(WorkdayFault)
    @app.exception_handler(IncompleteData)
    @app.exception_handler(ServiceNowError)
    async def upstream(_, exc):
        return JSONResponse({"detail": str(exc)}, 502)

    @app.exception_handler(httpx.HTTPError)
    async def unreachable(_, exc):
        return JSONResponse({"detail": f"Workday couldn't be reached ({type(exc).__name__})."}, 502)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/status", dependencies=guarded)
    def status():
        """What it is connected to. No logins."""
        return {"tenant": s.workday.tenant, "workday": urlsplit(s.workday.base_url).hostname, "servicenow": urlsplit(s.servicenow_url).hostname, "groups": s.requests["groups"]}

    @app.get("/workers", dependencies=guarded)
    def workers():
        now = {w["worker_id"]: w for w in workday.workers(today())}
        soon = {w["worker_id"]: w for w in workday.workers(today() + AHEAD)}
        # People who haven't started yet come from the later view. Everyone else is shown as they are today.
        rows, summary = s.fields.apply("worker", [*now.values(), *(w for i, w in soon.items() if i not in now)])
        return {"workers": rows, "kept": list(summary["kept"]), "dropped": list(summary["dropped"])}

    @app.get("/access/{worker_id}", dependencies=guarded)
    def access(worker_id: WorkerId):
        return servicenow.access(worker_id)

    @app.get("/groups/{group}/members", dependencies=guarded)
    def members(group: str):
        if group not in s.requests["groups"]:
            raise HTTPException(404, "No such group.")
        return servicenow.members(group)

    @app.get("/requests", dependencies=guarded)
    def tickets():
        return servicenow.tickets()

    @app.get("/requests/{request_id}", dependencies=guarded)
    def ticket(request_id: Annotated[str, InPath(pattern=REQUEST_ID)]):
        return servicenow.ticket(request_id) or {"number": None}

    @app.post("/requests", dependencies=guarded)
    def send(out: Outgoing):
        template = s.requests["templates"].get(out.template)
        if not template:
            raise HTTPException(422, "No such template.")
        if bool(template.get("needs_group")) != bool(out.group) or (out.group and out.group not in s.requests["groups"]):
            raise HTTPException(422, "The group is missing, not needed or not on the list.")
        if template.get("needs_person") and out.approved_by in (None, out.worker_id):
            raise HTTPException(422, "This request needs approval by someone it doesn't affect.")
        # The name comes from Workday, not from the core.
        name = re.sub(r"\s+", " ", workday.worker(out.worker_id, out.contingent, max(today(), out.due))["name"])[:80]
        group = s.requests["groups"].get(out.group, "")
        lines = [f"Worker: {name}", f"Worker ID: {out.worker_id}", f"Action: {template['action']}", *([f"Group: {group}"] if group else []),
                 f"Due: {out.due.isoformat()}", f"Approved by: {out.approved_by or 'standing rule'}", f"Reference: {out.id}"]
        with sending:
            return servicenow.raise_ticket(out.id, template["title"].format(worker=name, group=group), "\n".join(lines))

    return app
