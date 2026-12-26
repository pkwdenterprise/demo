"""The core: encrypted data, rules, approvals, the log and the web pages. It can reach only the gateway.

People choose who they are from a menu, which is a demo and not a login. So this only runs against the invented
company, and only answers requests addressed to this computer.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import yaml
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from wdkit import signin
from wdkit.approvals import Conflict
from wdkit.authz import Denied, Principal
from wdkit.explain import Explainer
from wdkit.llm import ChatModel
from wdkit.store import Store, load_key

from . import checks
from .chat import SUGGESTIONS, Chat, Choice, Source
from .engine import Engine
from .explain import explain
from .gateway_client import Gateway, GatewayError

CONFIG = Path(os.environ.get("APPLIANCE_CONFIG", Path(__file__).resolve().parents[2] / "config"))
DATA = Path(os.environ.get("WDKIT_DATA", Path(__file__).resolve().parents[2] / "data"))


class Decision(BaseModel):
    approve: bool


class Answer(BaseModel):
    has_left: bool


class Question(BaseModel):
    source: Source
    question: str | None = Field(default=None, min_length=1, max_length=300)
    suggestion: int | None = Field(default=None, ge=0, le=9)


def chat_model() -> ChatModel | None:
    """The chat has its own setting, so that a slow local model never holds up the case pages."""
    url, name = os.environ.get("CHAT_MODEL_URL"), os.environ.get("CHAT_MODEL")
    return ChatModel(url, name, http=httpx.Client(timeout=300, trust_env=False)) if url and name else None


def build() -> Engine:
    if not (token := os.environ.get("GATEWAY_TOKEN")):
        raise RuntimeError("The core needs GATEWAY_TOKEN.")
    key = load_key(DATA)
    DATA.mkdir(parents=True, exist_ok=True)
    gateway = Gateway(httpx.Client(base_url=os.environ.get("GATEWAY_URL", "http://127.0.0.1:8070"), timeout=90, trust_env=False), token)
    return Engine(Store(DATA / "appliance.db", key), gateway, yaml.safe_load((CONFIG / "access.yaml").read_text()))


def create_app(engine: Engine | None = None, model: ChatModel | None = None, reach=checks.reachable, chat: ChatModel | None = None) -> FastAPI:
    auth, every = signin.DemoSignIn(), int(os.environ.get("CHECK_SECONDS", "0"))
    listed = {f for f, rule in yaml.safe_load((CONFIG / "fields.yaml").read_text())["datasets"]["worker"].items() if rule != "drop"}

    def connect(e: Engine) -> None:
        """Only the invented company may be used without a real login."""
        if e.meta("connections") is None:
            status = e.gateway.status()
            auth.check_tenant(status["tenant"])
            e._set("connections", status)

    def full_check(e: Engine, who: str = "appliance") -> dict:
        connect(e)
        return e.check(who)

    async def keep_checking(e: Engine):
        while True:
            try:
                await asyncio.to_thread(full_check, e)
            except GatewayError as exc:
                print(f"Check failed: {exc}", flush=True)
            except Exception as exc:  # one bad round mustn't stop the next
                print(f"Check failed: {type(exc).__name__}", flush=True)
            await asyncio.sleep(every)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine or build()
        app.state.explainer = Explainer(model or (ChatModel.from_env() if engine is None else None))
        app.state.chat = Chat(app.state.engine, chat or chat_model())
        task = asyncio.create_task(keep_checking(app.state.engine)) if every else None
        yield
        if task:
            task.cancel()

    app = FastAPI(title="Private AI Appliance", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def get_engine(request: Request) -> Engine:
        return request.app.state.engine

    E = Depends(get_engine)

    def allowed(action: str | None = None):
        def check(request: Request, e: Engine = E) -> Principal:
            who = None
            try:
                who = e.policy.principal(auth.user(request))
                if who.id == "appliance":
                    raise Denied("Unknown user.")
                if action:
                    e.policy.require(who, action)
            except Denied:
                e.audit.record(who.id if who else "unknown", action or "sign-in", "denied")
                raise
            return who
        return Depends(check)

    @app.exception_handler(Denied)
    async def denied(_, exc: Denied):
        return JSONResponse({"detail": exc.reason}, 403)

    @app.exception_handler(KeyError)
    async def missing(_, exc):
        return JSONResponse({"detail": "Not found."}, 404)

    @app.exception_handler(Conflict)
    async def conflict(_, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(GatewayError)
    async def gateway(_, exc):
        return JSONResponse({"detail": str(exc)}, 502)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        if request.url.path != "/api/health" and not auth.host_ok(request.url.hostname):
            return JSONResponse({"detail": "This demo only answers on this computer."}, 400)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/people")
    def people(e: Engine = E):
        return [{"id": p.id, "name": p.name, "title": p.title} for p in e.policy.principals.values() if p.id != "appliance"]

    @app.get("/api/session")
    def session(request: Request, who: Principal = allowed(), e: Engine = E):
        model = request.app.state.explainer.model
        return {"name": who.name, "can": e.policy.roles[who.role]["actions"], "connections": e.meta("connections"), "fields": e.meta("fields"),
                "last_check": e.meta("last_check"), "model": model.name if model else None,
                "chat": {"model": c.name if (c := request.app.state.chat.model) else None, "suggestions": {k: [s[0] for s in v] for k, v in SUGGESTIONS.items()}}}

    @app.get("/api/cases")
    def cases(who: Principal = allowed("cases.view"), e: Engine = E):
        return e.view(who)

    @app.get("/api/cases/{case_id}")
    def case(case_id: str, request: Request, who: Principal = allowed("cases.view"), e: Engine = E):
        found = next((c for c in e.view(who) if c["id"] == case_id), None)
        if not found:  # the same answer whether it doesn't exist or isn't yours to see
            raise KeyError(case_id)
        names = [(w["worker_id"], w["name"]) for w in e.workers().values()]
        return {**found, "explanation": explain(request.app.state.explainer, found, names, e.config["labels"])}

    @app.post("/api/cases/{case_id}/answer")
    def answer(case_id: str, body: Answer, who: Principal = allowed("answer.leaving"), e: Engine = E):
        e.answer(who, case_id, body.has_left)
        return {"ok": True}

    @app.post("/api/approvals/{approval_id}")
    def decide(approval_id: str, body: Decision, who: Principal = allowed("cases.view"), e: Engine = E):
        try:
            e.decide(who, approval_id, body.approve)
        except Denied as exc:
            e.audit.record(who.id, "decide", "denied", approval=approval_id, reason=exc.reason)
            raise
        return {"ok": True}

    @app.post("/api/chat")
    def ask(body: Question, request: Request, who: Principal = allowed("chat.ask"), e: Engine = E):
        chat = request.app.state.chat
        if body.suggestion is not None:
            if body.suggestion >= len(SUGGESTIONS[body.source]):
                raise KeyError("suggestion")
            _, lookup, args = SUGGESTIONS[body.source][body.suggestion]
            return chat.run(who, body.source, Choice(lookup=lookup, **args))
        if not body.question or not chat.model:
            raise Conflict("Typed questions need the chat model. Start the demo with --chat, or use a suggestion.")
        return chat.ask(who, body.source, body.question)

    @app.post("/api/check")
    def check(who: Principal = allowed("cases.check"), e: Engine = E):
        return full_check(e, who.id)

    @app.get("/api/log")
    def log(who: Principal = allowed("audit.view"), e: Engine = E):
        names = {**{p.id: p.name for p in e.policy.principals.values()}, "unknown": "Unknown"}
        return {"verified": e.audit.verify(), "entries": [{**r, "actor": names.get(r["actor"], r["actor"])} for r in e.audit.recent(200)]}

    @app.get("/api/checks")
    def ground_rules(who: Principal = allowed("checks.view"), e: Engine = E):
        return checks.run(e, listed, reach)

    @app.post("/api/reset")
    def reset(who: Principal = allowed("demo.reset"), e: Engine = E):
        e.reset(who)
        return full_check(e, who.id)

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app
