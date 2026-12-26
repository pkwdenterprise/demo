"""HTTP layer. Every route checks permission first, then calls one domain function."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from wdkit import signin
from wdkit.approvals import Conflict
from wdkit.authz import Denied, Principal
from wdkit.contracts import describe
from wdkit.llm import ChatModel
from wdkit.privacy import Pseudonymizer, reidentification_risk

from .apps import assistant, integration, payroll, process, reconcile, regression, reports, security
from .context import NOW, Context, build

RISK_FIELDS = ("department", "location", "title", "hire_year", "tenure_band")


class NotSignedIn(Exception):
    pass


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class PlanBody(BaseModel):
    measure: str
    dimensions: list[str] = []
    filters: dict[str, list[str]] = {}
    as_of: str | None = None
    start: str | None = None
    end: str | None = None

    def plan(self) -> reports.Plan:
        return reports.Plan(self.measure, tuple(self.dimensions), self.filters, self.as_of, self.start, self.end)


class Drill(BaseModel):
    plan: PlanBody
    group: dict[str, str | int | None] = {}


class Correction(BaseModel):
    findings: list[str] = Field(min_length=1, max_length=100)


class Access(BaseModel):
    user: str
    action: str
    domain: str
    target: str


class AccessChange(Access):
    option: str


class Turn(BaseModel):
    text: str = Field(default="", max_length=500)
    task_id: str | None = None
    values: dict[str, str] = {}


class Decision(BaseModel):
    approve: bool


def create_app(ctx: Context | None = None, auth: signin.DemoSignIn | signin.OidcSignIn | None = None) -> FastAPI:
    auth = auth or signin.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ctx = ctx or build(model=ChatModel.from_env())
        auth.check_tenant(app.state.ctx.client.s.tenant)
        if ctx is None and auth.mode == "demo":
            app.state.ctx.approvals.archive()  # the demo starts fresh, and real requests survive a restart
        _register(app.state.ctx)
        yield

    app = FastAPI(title="Workday portfolio", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

    def get_ctx(request: Request) -> Context:
        return request.app.state.ctx

    def allowed(action: str):
        """Dependency: the caller, if they may do this. Refusals are recorded."""
        def check(request: Request, ctx: Context = Depends(get_ctx)) -> Principal:
            who, user = None, auth.user(request)
            if auth.mode == "oidc" and user is None:
                ctx.audit.record("unknown", action, "denied")
                raise NotSignedIn
            try:
                who = ctx.policy.principal(user)
                ctx.policy.require(who, action)
            except Denied:
                ctx.audit.record(who.id if who else "unknown", action, "denied")
                raise
            return who
        return Depends(check)

    C = Depends(get_ctx)

    @app.exception_handler(Denied)
    async def denied(_, exc: Denied):
        return JSONResponse({"detail": exc.reason, "denied": True}, 403)

    @app.exception_handler(NotSignedIn)
    async def not_signed_in(_, exc):
        return JSONResponse({"detail": "Sign in first."}, 401)

    @app.exception_handler(KeyError)
    async def missing(_, exc):
        return JSONResponse({"detail": "Not found."}, 404)

    @app.exception_handler(Conflict)
    async def conflict(_, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        if request.url.path != "/api/health" and not auth.host_ok(request.url.hostname):
            return JSONResponse({"detail": "This app doesn't answer at that address."}, 400)
        response = await call_next(request)
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
        return response

    # ---- shell ----
    @app.get("/api/health")
    def health(ctx: Context = C):
        return {"ok": True}

    @app.get("/api/session")
    def session(request: Request, ctx: Context = C):
        people = ctx.policy.principals
        if auth.mode == "oidc":  # nobody learns who else has access
            people = {i: p for i, p in people.items() if i == auth.user(request)}
        return {
            "auth": auth.mode,
            "now": NOW.isoformat(timespec="minutes"), "engine": ctx.model.name if ctx.model else None,
            "personas": [{"id": p.id, "name": p.name, "title": p.title, "actions": ctx.policy.roles[p.role]["actions"]} for p in people.values()],
        }

    def oidc() -> signin.OidcSignIn:
        if auth.mode != "oidc":
            raise KeyError("sign-in")
        return auth

    def cookie(response, name: str, value: str, seconds: int):
        response.set_cookie(name, value, max_age=seconds, path="/", httponly=True, secure=auth.secure, samesite="lax")

    @app.get("/auth/login")
    def login():
        try:
            url, state = oidc().begin()
        except signin.SignInFailed as exc:
            app.state.ctx.audit.record("unknown", "auth.sign_in", "failed", reason=str(exc))
            return RedirectResponse("/?signin=failed", 303)
        response = RedirectResponse(url, 303)
        cookie(response, auth.login_cookie, state, signin.LOGIN_SECONDS)
        return response

    @app.get("/auth/callback")
    def callback(request: Request, code: str | None = None, state: str | None = None, ctx: Context = C):
        problem = None
        try:
            worker = oidc().finish(code, state, request.cookies.get(auth.login_cookie))
            if worker not in ctx.policy.principals:
                problem = "unknown"
                ctx.audit.record(worker, "auth.sign_in", "denied", reason="not in the access policy")
        except signin.SignInFailed as exc:
            problem = "failed"
            ctx.audit.record("unknown", "auth.sign_in", "failed", reason=str(exc))
        response = RedirectResponse(f"/?signin={problem}" if problem else "/", 303)
        if not problem:
            cookie(response, auth.session_cookie, auth.open_session(worker), signin.SESSION_SECONDS)
            ctx.audit.record(worker, "auth.sign_in", "ok")
        response.delete_cookie(auth.login_cookie, path="/", httponly=True, secure=auth.secure, samesite="lax")
        return response

    @app.post("/auth/logout")
    def logout(request: Request, ctx: Context = C):
        who = oidc().user(request)
        if who is None:
            raise NotSignedIn
        auth.close_session(request.cookies.get(auth.session_cookie))
        ctx.audit.record(who, "auth.sign_out", "ok")
        response = JSONResponse({"ok": True})
        response.delete_cookie(auth.session_cookie, path="/", httponly=True, secure=auth.secure, samesite="lax")
        return response

    # ---- 1 reconciliation ----
    @app.get("/api/reconcile")
    def reconcile_all(ctx: Context = C, who: Principal = allowed("reconcile.view")):
        return reconcile.reconcile(ctx)

    @app.get("/api/reconcile/{finding_id}")
    def reconcile_one(finding_id: str, ctx: Context = C, who: Principal = allowed("reconcile.view")):
        finding = next((f for f in reconcile.reconcile(ctx)["findings"] if f["id"] == finding_id), None)
        if not finding:
            raise KeyError(finding_id)
        return {"finding": finding, "answer": reconcile.explain(ctx, finding)}

    @app.post("/api/reconcile/plan")
    def reconcile_plan(body: Correction, ctx: Context = C, who: Principal = allowed("propose.correction_plan")):
        known = {f["id"]: f for f in reconcile.reconcile(ctx)["findings"]}
        chosen = sorted(set(body.findings))
        items = [{k: known[i][k] for k in ("id", "system", "worker_id", "name", "fix")} for i in chosen]
        return ctx.approvals.propose(who, "correction_plan", "|".join(chosen), f"Correction plan with {len(items)} {'change' if len(items) == 1 else 'changes'}", {"items": items}, affects=[i["worker_id"] for i in items if i["worker_id"]])

    # ---- 2 payroll ----
    @app.post("/api/payroll/ask")
    def payroll_ask(body: Ask, ctx: Context = C, who: Principal = allowed("payroll.view")):
        result = payroll.ask(ctx, body.question, ctx.scope(who))
        ctx.audit.record(who.id, "payroll.view", result["status"], worker=(result.get("worker") or {}).get("worker_id"))
        return result

    # ---- 3 reports ----
    def _report(call):
        try:
            return call()
        except reports.NeedsDetail as exc:
            return {"status": "clarify", "message": str(exc)}
        except PermissionError as exc:
            return {"status": "blocked", "message": str(exc)}

    @app.post("/api/reports/ask")
    def report_ask(body: Ask, ctx: Context = C, who: Principal = allowed("reports.view")):
        def go():
            plan, engine = reports.parse(ctx, body.question)
            return {"status": "ok", "engine": engine, **reports.run(ctx, who, plan)}
        result = _report(go)
        ctx.audit.record(who.id, "reports.view", result["status"], plan=result.get("plan"))
        return result

    @app.post("/api/reports/drill")
    def report_drill(body: Drill, ctx: Context = C, who: Principal = allowed("reports.view")):
        return _report(lambda: {"status": "ok", "rows": reports.drill(ctx, who, body.plan.plan(), body.group)})

    @app.post("/api/reports/csv")
    def report_csv(body: PlanBody, ctx: Context = C, who: Principal = allowed("reports.view")):
        result = _report(lambda: reports.run(ctx, who, body.plan()))
        if "rows" not in result:
            raise HTTPException(400, result["message"])
        ctx.audit.record(who.id, "reports.export", "ok", plan=result["plan"])
        return PlainTextResponse(reports.to_csv(result), media_type="text/csv")

    # ---- 4 processes ----
    @app.get("/api/process")
    def process_list(ctx: Context = C, who: Principal = allowed("process.view")):
        return process.list_instances(ctx)

    @app.get("/api/process/{instance_id}")
    def process_one(instance_id: str, ctx: Context = C, who: Principal = allowed("process.view")):
        return process.investigate(ctx, instance_id)

    @app.post("/api/process/{instance_id}/escalate")
    def process_escalate(instance_id: str, ctx: Context = C, who: Principal = allowed("propose.escalation")):
        found = process.investigate(ctx, instance_id)
        if not found["proposal"]:
            raise HTTPException(400, "There is nothing to escalate on this one.")
        return ctx.approvals.propose(who, "escalation", instance_id, f"{instance_id}: {found['proposal']['message']}", found["proposal"])

    # ---- 5 integrations ----
    @app.get("/api/integration")
    def runs(ctx: Context = C, who: Principal = allowed("integration.view")):
        return integration.list_runs(ctx)

    @app.get("/api/integration/{run_id}")
    def run_one(run_id: str, ctx: Context = C, who: Principal = allowed("integration.view")):
        return {k: v for k, v in integration.diagnose(ctx, run_id).items() if k != "replay_payload"}

    @app.post("/api/integration/{run_id}/dry-run")
    def dry_run(run_id: str, ctx: Context = C, who: Principal = allowed("propose.integration_replay")):
        result = _replay(ctx, run_id, True)
        ctx.audit.record(who.id, "integration.dry_run", "ok" if result.get("accepted") else "rejected", run=run_id)
        return result

    @app.post("/api/integration/{run_id}/replay")
    def replay(run_id: str, ctx: Context = C, who: Principal = allowed("propose.integration_replay")):
        tested = _replay(ctx, run_id, True)
        if not tested.get("accepted"):
            raise HTTPException(400, "The dry run didn't pass, so a replay can't be requested.")
        return ctx.approvals.propose(who, "integration_replay", tested["file_key"], f"Replay {run_id} to the payroll vendor", {"run_id": run_id, "file_key": tested["file_key"]})

    # ---- 6 regression ----
    @app.get("/api/regression")
    def regression_run(ctx: Context = C, who: Principal = allowed("regression.view")):
        return regression.run(ctx)

    # ---- 7 security ----
    @app.get("/api/security/people")
    def security_people(ctx: Context = C, who: Principal = allowed("security.view")):
        config = security.load(ctx)
        users = {m["worker_id"] for g in config["groups"] for m in g["members"]} | {"21006"}
        rows = ctx.store.query("SELECT worker_id, name, title, department FROM worker WHERE status='Active' ORDER BY name, worker_id")
        return {"users": [r for r in rows if r["worker_id"] in users], "targets": rows, "domains": sorted({p["domain"] for p in config["policies"]})}

    @app.post("/api/security/ask")
    def security_ask(body: Ask, ctx: Context = C, who: Principal = allowed("security.view")):
        parsed = security.parse(ctx, body.question)
        if parsed["status"] != "ok":
            return parsed
        parsed.pop("status")
        return {"status": "ok", **security.investigate(ctx, **parsed)}

    @app.post("/api/security/check")
    def security_check(body: Access, ctx: Context = C, who: Principal = allowed("security.view")):
        return {"status": "ok", **security.investigate(ctx, body.user, body.action, body.domain, body.target)}

    @app.post("/api/security/propose")
    def security_propose(body: AccessChange, ctx: Context = C, who: Principal = allowed("propose.security_change")):
        found = security.investigate(ctx, body.user, body.action, body.domain, body.target)
        option = next((o for o in found["options"] if o["id"] == body.option), None)
        if not option:
            raise KeyError(body.option)
        if option["broad"]:
            raise Denied("This change is too broad to request here.")
        return ctx.approvals.propose(who, "security_change", option["id"], f"{option['label']}: {option['user_name']}", {"change": option["change"], "new_records": option["new_records"]}, affects=security.affects(ctx, option["change"]))

    # ---- 8 assistant ----
    @app.post("/api/assistant")
    def assistant_turn(body: Turn, ctx: Context = C, who: Principal = allowed("assistant.use")):
        return assistant.respond(ctx, who, body.text, body.task_id, body.values)

    @app.post("/api/assistant/confirm")
    def assistant_confirm(body: Turn, ctx: Context = C, who: Principal = allowed("propose.hr_request")):
        reply = assistant.respond(ctx, who, "", body.task_id, body.values)
        if reply["status"] != "ready" or not reply["writes"]:
            raise HTTPException(400, "The request isn't complete.")
        return ctx.approvals.propose(who, "hr_request", f"{who.id}|{reply['draft']}", f"{who.name}: {reply['draft']}", {"task": reply["task"]["id"], "values": reply["values"]}, affects=[who.id])

    # ---- toolkit ----
    @app.get("/api/approvals")
    def approvals(ctx: Context = C, who: Principal = allowed("approvals.view")):
        names = ctx.names()
        items = [a for a in ctx.approvals.list() if a["requested_by"] == who.id or ctx.policy.can(who, f"approve.{a['kind']}")]
        return [{**a, "requested_by_name": names.get(a["requested_by"]), "decided_by_name": names.get(a["decided_by"]),
                 "can_decide": a["status"] == "pending" and ctx.approvals.may_decide(who, a)} for a in items]

    @app.post("/api/approvals/{approval_id}")
    def decide(approval_id: str, body: Decision, ctx: Context = C, who: Principal = allowed("approvals.view")):
        return ctx.approvals.decide(who, approval_id, body.approve)

    @app.get("/api/approvals/{approval_id}/plan.csv")
    def approved_plan(approval_id: str, ctx: Context = C, who: Principal = allowed("reconcile.view")):
        item = ctx.approvals.get(approval_id)
        if item["kind"] != "correction_plan" or item["status"] != "done":
            raise HTTPException(400, "Only an approved correction plan can be exported.")
        ctx.audit.record(who.id, "reconcile.export", "ok", approval=approval_id)
        return PlainTextResponse(reconcile.plan_csv(item["payload"]["items"]), media_type="text/csv")

    @app.get("/api/audit")
    def audit(ctx: Context = C, who: Principal = allowed("audit.view")):
        names = ctx.names()
        return {"check": ctx.audit.verify(), "entries": [{**e, "actor_name": names.get(e["actor"], e["actor"])} for e in ctx.audit.recent()]}

    @app.get("/api/toolkit")
    def toolkit(ctx: Context = C, who: Principal = allowed("toolkit.view")):
        sample = "Jordan Ellis (21013) was paid by bearer abc123def456. Reach them at jordan@example.com, 900-12-3456."
        contract = describe(regression.FILES["baseline"])
        return {"boundary": ctx.boundary, "outbound": {"before": sample, "after": Pseudonymizer(ctx.names().items()).hide(sample)},
                "risk_fields": RISK_FIELDS, "contract_elements": len(contract["elements"]), "encrypted": True}

    @app.get("/api/toolkit/risk")
    def risk(fields: str, ctx: Context = C, who: Principal = allowed("toolkit.view")):
        chosen = [f for f in fields.split(",") if f in RISK_FIELDS]
        if not chosen:
            raise HTTPException(400, "Pick at least one field.")
        rows = ctx.store.query(
            """SELECT department, location, title, substr(hire_date, 1, 4) AS hire_year,
                      CASE WHEN hire_date >= '2023-12-21' THEN 'Under 3 years' ELSE '3 years or more' END AS tenure_band
               FROM worker WHERE status='Active'""")
        return reidentification_risk(rows, chosen)

    @app.post("/api/reset")
    def reset(ctx: Context = C, who: Principal = allowed("demo.reset")):
        if auth.mode != "demo":
            raise Denied("Starting over is only for the demo.")
        ctx.reset()
        ctx.audit.record(who.id, "demo.reset", "ok")
        return {"ok": True}

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")
    return app


def _replay(ctx: Context, run_id: str, dry: bool) -> dict:
    try:
        return integration.send(ctx, run_id, dry)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _register(ctx: Context) -> None:
    """What happens when each kind of request is approved. All of it is simulated."""
    def replay(payload):
        result = integration.send(ctx, payload["run_id"], dry_run=False, expected_key=payload["file_key"])
        if not result.get("accepted"):
            raise RuntimeError(result.get("error") or "the vendor rejected the file")
        return {"message": f"Sent. The vendor imported {result['imported']} records.", **result}

    ctx.approvals.handlers.update({
        "correction_plan": lambda p: {"message": f"The plan with {len(p['items'])} changes is ready to export. No system was changed."},
        "escalation": lambda p: {"message": f"Simulated reminder sent to {p['to']}. The step itself was not approved."},
        "integration_replay": replay,
        "security_change": lambda p: security.commit(ctx, p["change"]),
        "hr_request": lambda p: {"message": "The simulated request was submitted."},
    })


app = create_app()
