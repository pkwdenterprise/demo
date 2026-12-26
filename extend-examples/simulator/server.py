"""One server for every example. The caller's identity comes from a menu, because this is a demo."""
import importlib.util
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import yaml
from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import portfolio
from portfolio.context import NOW, Context, build
from wdkit.authz import Denied
from wdkit.signin import DemoSignIn

from .design import DELIVERED, GROUPS, NOTE, ROOT, by_text, field_note
from .engine import MANAGER, SELF, App, Invalid


class Simulator:
    def __init__(self, ctx: Context):
        DemoSignIn().check_tenant(ctx.client.s.tenant)  # there is no login here, so no real tenant either
        self.ctx, self.lock = ctx, threading.RLock()
        self.people = yaml.safe_load((ROOT / "people.yaml").read_text())
        ctx.store.execute("CREATE TABLE IF NOT EXISTS record (app TEXT, object TEXT, id TEXT, data TEXT, PRIMARY KEY (app, object, id))")
        self._load_workers()
        self.apps: dict[str, App] = {}
        for folder in sorted(ROOT.glob("[0-9][0-9]-*")):
            app = _app_class(folder)(self, folder)
            self.apps[app.id] = app
        self._seed()

    def _load_workers(self):
        self.workers = {w["worker_id"]: w for w in self.ctx.store.query("SELECT worker_id, name, title, department_id, department, location, manager_id, hire_date, termination_date, status FROM worker")}
        self.managers = {w["manager_id"] for w in self.workers.values()}

    def _seed(self):
        for app in self.apps.values():
            app.seed()

    def groups(self, who: str) -> set[str]:
        return {SELF, *self.people[who], *([MANAGER] if who in self.managers else [])}

    def reset(self):
        self.ctx.reset()
        self.ctx.store.execute("DELETE FROM record")
        self._load_workers()
        self._seed()


def _app_class(folder: Path):
    spec = importlib.util.spec_from_file_location("example_" + folder.name.replace("-", "_"), folder / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Example


def create_app(sim: Simulator | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.sim = sim or Simulator(build(db_path=":memory:"))
        yield

    api = FastAPI(title="Workday Extend examples (simulated)", lifespan=lifespan, docs_url=None, redoc_url=None)

    def caller(request: Request, user: str | None) -> tuple[Simulator, str]:
        s = request.app.state.sim
        if user not in s.people:
            s.ctx.audit.record("unknown", "extend.open", "denied")
            raise Denied("Unknown user.")
        return s, user

    for error, code in ((Denied, 403), (Invalid, 400), (KeyError, 404)):
        @api.exception_handler(error)
        async def failed(_, exc, code=code):
            return JSONResponse({"detail": "Not found." if code == 404 else str(exc)}, code)

    @api.middleware("http")
    async def headers(request: Request, call_next):
        if request.url.path != "/api/health" and not DemoSignIn().host_ok(request.url.hostname):
            return JSONResponse({"detail": "This app doesn't answer at that address."}, 400)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
        return response

    @api.get("/api/health")
    def health():
        return {"ok": True}

    @api.get("/api/session")
    def session(request: Request):
        s = request.app.state.sim
        return {"now": NOW.isoformat(timespec="minutes"), "note": NOTE, "personas": [{"id": p, "name": s.workers[p]["name"], "title": s.workers[p]["title"], "actions": []} for p in s.people],
                "apps": [{"id": a.id, "number": a.design["number"], "name": a.design["name"], "question": a.design["question"], "summary": a.design["summary"], "built_from": a.design.get("built_from"),
                          "people": a.design["people"]} for a in sorted(s.apps.values(), key=lambda a: a.design["number"])]}

    @api.get("/api/apps/{app_id}")
    def page(app_id: str, request: Request, screen: str | None = None, rec: str | None = None, x_demo_user: str | None = Header(None)):
        s, who = caller(request, x_demo_user)
        with s.lock:
            app = s.apps[app_id]
            try:
                result = app.page(who, screen, rec)
            except Denied:
                s.ctx.audit.record(who, f"{app_id}.view", "denied", screen=screen, record=rec)
                raise
            return {**result, "waiting": {p["id"]: len(app.mine(p["id"])) for p in app.design["people"]}}

    @api.get("/api/apps/{app_id}/design")
    def show_design(app_id: str, request: Request):
        d = request.app.state.sim.apps[app_id].design
        return {**d, "objects": [{**o, "fields": [{**f, "note": field_note(f), "target": DELIVERED.get(f.get("target"), f.get("target"))} for f in o["fields"]]} for o in d["objects"]],
                "processes": [{**p, "steps": [{**x, "by": by_text(x["by"])} for x in p["steps"]]} for p in d["processes"]],
                "groups": {g: GROUPS[g] for g in sorted({x["group"] for x in d["security"]})}}

    @api.post("/api/apps/{app_id}/{action}")
    def act(app_id: str, action: str, values: dict, request: Request, x_demo_user: str | None = Header(None)):
        s, who = caller(request, x_demo_user)
        with s.lock:
            return s.apps[app_id].act(who, action, values)

    @api.post("/api/reset")
    def reset(request: Request, x_demo_user: str | None = Header(None)):
        s, who = caller(request, x_demo_user)
        with s.lock:
            s.reset()
            s.ctx.audit.record(who, "demo.reset", "ok")
        return {"message": "Everything is back to the starting point."}

    # The portfolio's own helpers and styles are reused, so both sites look and behave the same.
    api.mount("/shared", StaticFiles(directory=Path(portfolio.__file__).parent / "web"), name="shared")
    api.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")
    return api


app = create_app()
