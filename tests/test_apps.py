"""Each test maps to an acceptance criterion."""
import json
import sqlite3

import pytest
from conftest import ANALYST, APPROVER, EMPLOYEE, HRIS, MANAGER, PAYROLL, FakeModel
from fastapi.testclient import TestClient

from mock_workday.server import create_app as create_mock
from portfolio.apps import integration, payroll, process, reconcile, regression, reports, security
from portfolio.context import build, vendor_client
from wdkit.paths import FIXTURES


def fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


def texts(answer, kind=None):
    return " ".join(s["text"] for s in answer["statements"] if kind in (None, s["kind"]))


# 1 ---- reconciliation
def test_reconcile_finds_exactly_the_seeded_discrepancies(ctx):
    found = sorted([f["kind"], f["worker_id"], f["system"]] for f in reconcile.reconcile(ctx)["findings"])
    assert found == fixture("expected_discrepancies")


def test_reconcile_duplicate_names_are_not_confused(ctx):
    lees = {w["worker_id"] for w in ctx.store.query("SELECT worker_id FROM worker WHERE name='Jordan Lee'")}
    assert len(lees) == 2
    assert not lees & {f["worker_id"] for f in reconcile.reconcile(ctx)["findings"]}


def test_reconcile_totals_tie_out(ctx):
    for t in reconcile.reconcile(ctx)["totals"]:
        assert t["unexplained"] == 0
        assert t["hr_total"] + t["explained"] + t["rounding"] == t["vendor_total"]


def test_reconcile_every_finding_is_explained_with_evidence(ctx):
    for f in reconcile.reconcile(ctx)["findings"]:
        assert all(s["cites"] for s in reconcile.explain(ctx, f)["statements"])


def test_csv_cells_cannot_run_as_formulas():
    assert reconcile.csv_safe("=1+1") == "'=1+1"
    assert reconcile.csv_safe("-12.50") == "-12.50"


# 2 ---- payroll
def test_payroll_components_always_sum_to_net_change(ctx):
    checked = 0
    for w in ctx.store.query("SELECT DISTINCT worker_id FROM pay_result"):
        c = payroll.compare(ctx, w["worker_id"])
        if c:
            checked += 1
            assert sum(x["delta"] for x in c["components"]) + c["unresolved"] == c["net_change"]
    assert checked > 100


def test_payroll_800_drop(ctx):
    r = payroll.ask(ctx, "Why did Jordan Ellis's net pay drop by $800?", ctx.names().keys())
    assert r["comparison"]["net_change"] == -80000
    causes = {x["component"]: x["cause"] for x in r["comparison"]["components"] if x.get("cause")}
    assert set(causes) == {"Base pay", "Health insurance"}
    assert "can't confirm" in texts(r["answer"], "unresolved")


def test_payroll_missing_evidence_is_unresolved(ctx):
    r = payroll.investigate(ctx, "21014")
    assert r["comparison"]["unresolved"] == -15000 and "$150.00" in texts(r["answer"], "unresolved")
    assert "Retro pay" in texts(payroll.investigate(ctx, "21015")["answer"], "unresolved")


def test_payroll_shared_name_asks_which(ctx):
    r = payroll.ask(ctx, "Why did Jordan Lee's pay change?", ctx.names().keys())
    assert r["status"] == "clarify" and len(r["options"]) == 2


# 3 ---- reports
def reference(sql, *params):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE w (id, department, location, hire, term)")
    db.executemany("INSERT INTO w VALUES (?,?,?,?,?)", [(w["worker_id"], w["department"], w["location"], w["hire_date"], w["termination_date"]) for w in fixture("workers")])
    return db.execute(sql, params).fetchall()


HERE = "hire <= '{0}' AND (term IS NULL OR term > '{0}')"


def ask(api, user, q):
    return api(user, "POST", "/reports/ask", {"question": q}).json()


def test_report_headcount_matches_reference(api):
    r = ask(api, ANALYST, "Headcount by department as of 2026-06-30")
    want = reference(f"SELECT department, COUNT(*) FROM w WHERE {HERE.format('2026-06-30')} GROUP BY 1 ORDER BY 1")
    assert [(x["department"], x["value"]) for x in r["rows"]] == want


def test_report_turnover_matches_reference(api):
    r = ask(api, ANALYST, "Turnover by location in 2026")
    for row in r["rows"]:
        left, = reference("SELECT COUNT(*) FROM w WHERE location=? AND term BETWEEN '2026-01-01' AND '2026-12-21'", row["location"])[0]
        opening, = reference(f"SELECT COUNT(*) FROM w WHERE location=? AND {HERE.format('2026-01-01')}", row["location"])[0]
        closing, = reference(f"SELECT COUNT(*) FROM w WHERE location=? AND {HERE.format('2026-12-21')}", row["location"])[0]
        assert (row["people"], row["opening"], row["closing"]) == (left, opening, closing)
        assert row["value"] == pytest.approx(left / ((opening + closing) / 2) * 100, abs=0.051)


def test_report_grouped_totals_equal_ungrouped(api):
    for q in ("Headcount{} as of 2026-12-01", "Terminations{} in 2026", "New hires{} in 2025"):
        total = ask(api, ANALYST, q.format(""))["rows"][0]["value"]
        for dims in (" by tenure", " by department and location", " by job title"):
            assert sum(r["value"] for r in ask(api, ANALYST, q.format(dims))["rows"]) == total


@pytest.mark.parametrize("q", [
    "Headcount by department", "Headcount as of 03/04/2026", "Headcount as of June 5", "Turnover last quarter", "Turnover recently by team",
    "How is morale?", "Headcount by gender as of today", "Headcount excluding Sales as of today", "Headcount as of 2030-01-01", "Headcount as of 2026-02-31",
])
def test_report_ambiguous_or_unsupported_questions_are_refused(api, q):
    assert ask(api, ANALYST, q)["status"] == "clarify"


def test_report_blocks_unauthorized_fields(api):
    q = "Average salary by department as of today"
    assert ask(api, ANALYST, q)["status"] == "blocked"
    assert ask(api, MANAGER, q)["status"] == "blocked"
    r = ask(api, PAYROLL, q)
    assert r["status"] == "ok" and "sql" in r


def test_report_plan_from_the_browser_is_checked_again(api):
    plan = {"measure": "average_salary", "as_of": "2026-12-21"}
    assert api(ANALYST, "POST", "/reports/csv", plan).status_code == 400
    assert api(ANALYST, "POST", "/reports/drill", {"plan": plan}).json()["status"] == "blocked"
    bad = {"measure": "headcount", "as_of": "2026-12-21", "dimensions": ["name; DROP TABLE worker"]}
    assert api(ANALYST, "POST", "/reports/csv", bad).status_code == 400


def test_report_small_salary_groups_are_hidden(api):
    r = ask(api, PAYROLL, "Average salary by job title as of today")
    small = [x for x in r["rows"] if x["people"] < 5]
    assert small and all(x["value"] is None for x in small)
    body = {"plan": r["plan"], "group": {"title": small[0]["title"]}}
    assert api(PAYROLL, "POST", "/reports/drill", body).json()["status"] == "blocked"


def test_report_manager_sees_only_their_line(api, ctx):
    r = ask(api, MANAGER, "Headcount by department as of today")
    assert [x["department"] for x in r["rows"]] == ["Engineering"]
    rows = api(MANAGER, "POST", "/reports/drill", {"plan": r["plan"], "group": {"department": "Engineering"}}).json()["rows"]
    assert len(rows) == r["rows"][0]["value"]
    assert not any("salary" in k for k in rows[0])


def test_report_model_plan_is_validated(ctx):
    ctx.model = FakeModel({"measure": "headcount; DROP TABLE worker", "as_of": "2026-12-01"})
    plan, engine = reports.parse(ctx, "Headcount as of 2026-12-01")
    assert engine == "rules" and plan.measure == "headcount"


# 4 ---- processes
def test_process_seeded_blockers(ctx):
    want = {"BP-301": "stalled", "BP-302": "on_track", "BP-303": "not_routed", "BP-304": "stalled", "BP-305": "stalled", "BP-306": "record_gap"}
    assert {i["instance_id"]: i["verdict"] for i in process.list_instances(ctx)} == want
    r = process.investigate(ctx, "BP-301")
    assert r["blockers"][0] == "comp_approval" and r["proposal"]["to"] == "Harper Osei"


def test_process_parallel_and_missing_events(ctx):
    r = process.investigate(ctx, "BP-302")
    assert set(r["blockers"]) == {"comp_approval", "equipment", "background"} and r["proposal"] is None
    gap = process.investigate(ctx, "BP-306")
    assert gap["gaps"] == ["access"] and "no completion event" in texts(gap["answer"], "unresolved")


def test_process_escalation_never_completes_a_step(api, ctx):
    before = process.investigate(ctx, "BP-301")["steps"]
    item = api(HRIS, "POST", "/process/BP-301/escalate").json()
    done = api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True}).json()
    assert done["status"] == "done" and "not approved" in done["result"]["message"]
    assert process.investigate(ctx, "BP-301")["steps"] == before


# 5 ---- integrations
def test_integration_fault_classes(ctx):
    want = {"INT-701": "mapping", "INT-702": "transport", "INT-703": "auth", "INT-704": "rate_limit", "INT-705": "schema", "INT-706": "business", "INT-707": "unknown"}
    assert {r["run_id"]: r["kind"] for r in integration.list_runs(ctx)} == want


def test_integration_unknown_stays_unresolved(ctx):
    for run_id in ("INT-706", "INT-707"):
        d = integration.diagnose(ctx, run_id)
        assert not d["can_replay"] and texts(d["answer"], "unresolved")


def test_integration_original_fails_and_fix_passes(api, ctx):
    raw = integration.diagnose(ctx, "INT-701")["payload"]
    reply = ctx.vendor.post("/external/payroll-vendor/imports?dry_run=true", content=raw.encode(), headers={"Authorization": "Bearer vendor-demo-token"})
    assert reply.status_code == 422
    for run_id in ("INT-701", "INT-705"):
        assert api(HRIS, "POST", f"/integration/{run_id}/dry-run").json()["accepted"]


def test_integration_replay_cannot_duplicate(api, ctx):
    item = api(HRIS, "POST", "/integration/INT-701/replay").json()
    done = api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True}).json()
    assert done["result"]["imported"] == 3 and done["result"]["total_records"] == 3
    again = integration.send(ctx, "INT-701", dry_run=False)
    assert again["duplicate"] and again["imported"] == 0 and again["total_records"] == 3


def test_only_the_approved_file_is_sent(api, ctx):
    item = api(HRIS, "POST", "/integration/INT-701/replay").json()
    table = ctx.config["mappings"]["cost_centers"]
    entry = table[max(table)][next(iter(table[max(table)]))]
    entry["to"] = "CC-1100"  # someone edits the mapping while the request waits
    done = api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True}).json()
    assert done["status"] == "failed" and "no longer the one that was approved" in done["result"]["message"]
    again = api(HRIS, "POST", "/integration/INT-701/replay").json()
    assert again["id"] != item["id"]
    assert api(APPROVER, "POST", f"/approvals/{again['id']}", {"approve": True}).json()["result"]["imported"] == 3


def test_the_vendor_never_shares_the_workday_connection(monkeypatch):
    workday = TestClient(create_mock())
    ctx = build(workday, ":memory:")
    assert ctx.vendor is None
    with pytest.raises(ValueError, match="No payroll vendor"):
        integration.send(ctx, "INT-702", dry_run=True)
    monkeypatch.setenv("VENDOR_BASE_URL", "https://vendor.example")
    assert vendor_client().base_url.host == "vendor.example"
    monkeypatch.delenv("VENDOR_TOKEN")
    with pytest.raises(RuntimeError, match="also needs VENDOR_TOKEN"):
        vendor_client()


def test_integration_responses_hide_secrets(api):
    for n in range(701, 708):
        body = api(HRIS, "GET", f"/integration/INT-{n}").text
        assert "eyJhbGciOi" not in body and "sk-demo" not in body


# 6 ---- regression
def test_regression_finds_breaking_and_additive_changes(ctx):
    r = regression.run(ctx)
    changes = {(c["path"], c["kind"]): c["breaking"] for c in r["changes"]}
    assert changes == {
        ("WorkerType/PayGroup", "requirement changed"): True, ("WorkerType/PreferredName", "added"): False,
        ("WorkerKind", "value removed"): True, ("Hire/Compensation approval", "route changed"): True, ("Hire/Send welcome note", "step added"): False,
    }
    failed = {t["name"] for t in r["tests"] if t["outcome"] == "regression"}
    assert failed == {"Accepts a record without PayGroup", "Accepts WorkerType = Temporary", "'Compensation approval' goes to the Compensation Partner"}
    assert not [t for t in r["tests"] if t["outcome"] == "invalid"]
    assert 0 < r["coverage"]["covered"] < r["coverage"]["total"] and r["coverage"]["missing"]
    assert "doesn't certify" in texts(r["answer"])


def test_regression_model_cannot_set_the_expected_result(ctx):
    ctx.model = FakeModel({"tests": [{"name": "Temp worker", "set": {"WorkerType": "Temporary"}, "accept": False}, {"name": "junk", "set": {"Nope": 1}}]})
    extra = [t for t in regression.run(ctx)["tests"] if t["author"] == "fake-model"]
    assert [(t["name"], t["outcome"]) for t in extra] == [("Temp worker", "regression")]


# 7 ---- security
CASES = [
    ("21005", "view", "Compensation", "21006", True, "allowed"),
    ("21005", "view", "Compensation", "21014", False, "out_of_scope"),
    ("21005", "modify", "Compensation", "21006", False, "no_permission"),
    ("21012", "view", "Compensation", "21015", False, "denied"),
    ("21009", "modify", "Compensation", "21014", True, "allowed"),
    ("21003", "view", "Worker profile", "21025", True, "allowed"),
    ("21003", "view", "Worker profile", "21006", False, "out_of_scope"),
    ("21002", "view", "Payroll results", "21013", True, "allowed"),
    ("21006", "view", "Worker profile", "21013", False, "no_permission"),
]


@pytest.mark.parametrize("user,action,domain,target,allowed,reason", CASES)
def test_security_decisions(ctx, user, action, domain, target, allowed, reason):
    d = security.decide(security.load(ctx), user, action, domain, target)
    assert (d["allowed"], d["reason"]) == (allowed, reason)


def test_security_suggests_least_privilege_and_never_admin(ctx):
    r = security.investigate(ctx, "21005", "view", "Compensation", "21014")
    first = r["options"][0]
    assert not first["broad"] and first["new_records"] == min(o["new_records"] for o in r["options"])
    assert "Administrator" not in texts(r["answer"], "recommendation").replace("Morgan", "")
    assert all(o["broad"] for o in r["options"] if "Administrator" in o["label"])


def test_security_blocked_user_gets_no_grant_options(ctx):
    r = security.investigate(ctx, "21012", "view", "Compensation", "21015")
    assert r["options"] == [] and "won't help" in texts(r["answer"])


def test_security_discloses_no_pay_data(api):
    body = api(HRIS, "POST", "/security/ask", {"question": "Why can't Dana Whitfield view compensation for Taylor Brandt?"})
    assert body.json()["decision"]["allowed"] is False
    assert "78000" not in body.text and "78,000" not in body.text and "annual_salary" not in body.text


def test_security_change_needs_approval_then_works(api, ctx):
    ask = {"user": "21005", "action": "view", "domain": "Compensation", "target": "21014"}
    options = api(HRIS, "POST", "/security/check", ask).json()["options"]
    broad = next(o for o in options if o["broad"])
    assert api(HRIS, "POST", "/security/propose", {**ask, "option": broad["id"]}).status_code == 403
    item = api(HRIS, "POST", "/security/propose", {**ask, "option": options[0]["id"]}).json()
    assert not api(HRIS, "POST", "/security/check", ask).json()["decision"]["allowed"]
    api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True})
    assert api(HRIS, "POST", "/security/check", ask).json()["decision"]["allowed"]


# 8 ---- assistant
@pytest.mark.parametrize("text,task", [
    ("How do I request leave?", "request-time-off"), ("I want to book a vacation", "request-time-off"), ("I moved to a new home", "change-address"),
    ("Update my bank account", "change-direct-deposit"), ("Where is my paystub?", "view-payslip"), ("We had a baby", "change-benefits"),
])
def test_assistant_intents(api, text, task):
    r = api(EMPLOYEE, "POST", "/assistant", {"text": text}).json()
    assert r["task"]["id"] == task and r["policy"]["id"].startswith("POL-") and r["link"].startswith("sim://")


def test_assistant_collects_details_then_confirms(api, ctx):
    r = api(EMPLOYEE, "POST", "/assistant", {"text": "I need vacation from December 28 to Dec 30"}).json()
    assert r["status"] == "ready" and r["values"] == {"leave_type": "Vacation", "start": "2026-12-28", "end": "2026-12-30"}
    assert ctx.approvals.list() == []
    item = api(EMPLOYEE, "POST", "/assistant/confirm", {"task_id": "request-time-off", "values": r["values"]}).json()
    assert item["status"] == "pending"


def test_assistant_asks_for_missing_and_bad_details(api):
    r = api(EMPLOYEE, "POST", "/assistant", {"text": "I need time off"}).json()
    assert r["status"] == "need" and r["ask"]["id"] == "leave_type"
    r = api(EMPLOYEE, "POST", "/assistant", {"text": "vacation 2026-12-30 to 2026-12-28"}).json()
    assert r["status"] == "need" and r["ask"]["id"] == "end" and r["problem"]
    assert api(EMPLOYEE, "POST", "/assistant/confirm", {"task_id": "request-time-off", "values": {"leave_type": "Vacation"}}).status_code == 400


def test_assistant_blocks_what_the_role_or_team_does_not_allow(api):
    assert api(EMPLOYEE, "POST", "/assistant", {"text": "Give Sam Okafor a raise"}).json()["status"] == "blocked"
    r = api(MANAGER, "POST", "/assistant", {"text": "Request a raise for Taylor Brandt effective 2027-01-04"}).json()
    assert r["status"] == "need" and "isn't in your team" in r["problem"]
    r = api(MANAGER, "POST", "/assistant", {"text": "Request a raise for Casey Lindqvist effective 2027-01-04"}).json()
    assert r["status"] == "ready"
    forged = {"task_id": "change-compensation", "values": {"worker": "Taylor Brandt (21014)", "effective": "2027-01-04"}}
    assert api(MANAGER, "POST", "/assistant/confirm", forged).status_code == 400


def test_assistant_unknown_request(api):
    assert api(EMPLOYEE, "POST", "/assistant", {"text": "Order me a pizza"}).json()["status"] == "unknown"
