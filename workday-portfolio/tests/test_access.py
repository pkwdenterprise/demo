"""Negative authorization tests, approvals and the Workday client."""
import httpx
import pytest
from conftest import ANALYST, APPROVER, EMPLOYEE, HRIS, MANAGER, PAYROLL
from fastapi.testclient import TestClient

import mock_workday.server as mock
from mock_workday.server import create_app as create_mock
from portfolio.apps import security
from wdkit.approvals import Approvals
from wdkit.audit import Audit
from wdkit.store import Store
from wdkit.workday import WD, IncompleteData, Settings, WorkdayClient, WorkdayFault

ROUTES = [
    ("GET", "/reconcile", None, {PAYROLL, APPROVER}), ("POST", "/reconcile/plan", {"findings": ["payroll-salary_mismatch-21016"]}, {PAYROLL}),
    ("POST", "/payroll/ask", {"question": "21013"}, {PAYROLL, APPROVER}),
    ("POST", "/reports/ask", {"question": "Headcount as of today"}, {PAYROLL, ANALYST, MANAGER, APPROVER}),
    ("GET", "/process", None, {ANALYST, HRIS, APPROVER}), ("POST", "/process/BP-301/escalate", None, {ANALYST, HRIS}),
    ("GET", "/integration", None, {HRIS, APPROVER}), ("GET", "/integration/INT-701", None, {HRIS, APPROVER}),
    ("POST", "/integration/INT-701/replay", None, {HRIS}), ("GET", "/regression", None, {HRIS, APPROVER}),
    ("GET", "/security/people", None, {HRIS, APPROVER}), ("GET", "/approvals", None, {PAYROLL, ANALYST, HRIS, APPROVER}),
    ("GET", "/audit", None, {HRIS, APPROVER}), ("GET", "/toolkit", None, {HRIS, APPROVER}),
]


@pytest.mark.parametrize("method,path,body,allowed", ROUTES)
def test_only_permitted_roles_get_in(api, method, path, body, allowed):
    for user in (PAYROLL, ANALYST, HRIS, MANAGER, EMPLOYEE, APPROVER, "99999", None):
        assert api(user, method, path, body).status_code == (200 if user in allowed else 403), user


def test_refusals_are_audited(api, ctx):
    api(EMPLOYEE, "POST", "/payroll/ask", {"question": "21013"})
    last = ctx.audit.recent(1)[0]
    assert (last["actor"], last["action"], last["outcome"]) == (EMPLOYEE, "payroll.view", "denied")


def test_approval_rules(api, ctx):
    body = {"findings": ["payroll-salary_mismatch-21016"]}
    item = api(PAYROLL, "POST", "/reconcile/plan", body).json()
    assert api(PAYROLL, "POST", "/reconcile/plan", body).json()["id"] == item["id"]  # no duplicate requests
    path = f"/approvals/{item['id']}"
    assert api(PAYROLL, "GET", path + "/plan.csv").status_code == 400
    assert api(PAYROLL, "POST", path, {"approve": True}).status_code == 403
    assert api(HRIS, "POST", path, {"approve": True}).status_code == 403
    assert api(APPROVER, "POST", path, {"approve": True}).json()["status"] == "done"
    assert api(APPROVER, "POST", path, {"approve": True}).status_code == 409
    assert "98,800.00" in api(PAYROLL, "GET", path + "/plan.csv").text
    assert ctx.audit.verify()["ok"]


def test_no_one_approves_their_own_request(api, ctx):
    ctx.policy.roles["approver"]["actions"].append("propose.escalation")
    assert api(APPROVER, "POST", "/process/BP-301/escalate").status_code == 409  # nobody else could approve it
    ctx.policy.roles["hris"]["actions"].append("approve.escalation")
    item = api(APPROVER, "POST", "/process/BP-301/escalate").json()
    assert api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True}).status_code == 403


def test_approvals_list_is_limited_to_your_own(api):
    api(PAYROLL, "POST", "/reconcile/plan", {"findings": ["payroll-salary_mismatch-21016"]})
    assert api(ANALYST, "GET", "/approvals").json() == []
    assert len(api(APPROVER, "GET", "/approvals").json()) == 1


def test_reset_restores_the_starting_state(api, ctx):
    item = api(PAYROLL, "POST", "/reconcile/plan", {"findings": ["payroll-salary_mismatch-21016"]}).json()
    api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": False})
    for who in (PAYROLL, HRIS, MANAGER):
        assert api(who, "POST", "/reset").status_code == 403
    assert api(APPROVER, "POST", "/reset").status_code == 200
    assert ctx.approvals.list() == [] and ctx.audit.verify()["ok"]
    kept = ctx.approvals.history()[0]
    assert (kept["id"], kept["status"], kept["decided_by"]) == (item["id"], "rejected", APPROVER)
    assert api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True}).status_code == 404


def _request_access(api, user):
    ask = {"user": user, "action": "view", "domain": "Time off", "target": "21013"}
    option = next(o for o in api(HRIS, "POST", "/security/check", ask).json()["options"] if not o["broad"])
    return api(HRIS, "POST", "/security/propose", {**ask, "option": option["id"]})


def test_no_one_approves_a_change_that_affects_them(api, ctx):
    assert _request_access(api, APPROVER).status_code == 409  # the only approver would gain the access
    ctx.policy.roles["payroll"]["actions"].append("approve.security_change")
    path = f"/approvals/{_request_access(api, APPROVER).json()['id']}"
    assert api(APPROVER, "POST", path, {"approve": True}).status_code == 403
    assert not next(a for a in api(APPROVER, "GET", "/approvals").json())["can_decide"]
    assert api(PAYROLL, "POST", path, {"approve": True}).json()["status"] == "done"
    assert security.affects(ctx, {"type": "extend_policy", "group": "SG-X"}) == []


def test_an_older_approval_table_is_upgraded():
    store = Store(":memory:", "k")
    store.execute("CREATE TABLE approval (id TEXT PRIMARY KEY, kind TEXT, dedupe_key TEXT, title TEXT, payload TEXT, status TEXT, requested_by TEXT, requested_at TEXT, decided_by TEXT, decided_at TEXT, result TEXT)")
    store.execute("INSERT INTO approval VALUES ('APR-1','x','k','t','{}','done','1','2026',NULL,NULL,NULL)")
    assert Approvals(store, Audit(store), None).get("APR-1")["affects"] == []


# ---- Workday client against the mock ----
def client(password="demo-only", tenant="larkfield_demo"):
    return WorkdayClient(Settings("http://testserver", tenant, "isu_portfolio", password, "isu_portfolio"), TestClient(create_mock()))


def test_paging_returns_everyone_once():
    small, big = client().workers(page_size=7), client().workers(page_size=500)
    assert small == big and len({w["worker_id"] for w in small}) == 134


def test_faults_and_bad_credentials():
    with pytest.raises(WorkdayFault, match="invalid username or password"):
        client(password="nope").workers()
    with pytest.raises(WorkdayFault, match="Count"):
        client().workers(page_size=5000)
    with pytest.raises(httpx.HTTPStatusError):
        client(password="nope").report("pay_results")


def test_ids_are_chosen_by_type_not_position():
    workers = client().workers()  # the mock lists the internal WID first
    ids = {w["worker_id"] for w in workers}
    assert {w["manager_id"] for w in workers} - {None} <= ids
    assert {w["department_id"][:4] for w in workers} == {"ORG-"}


@pytest.mark.parametrize("section,label", [
    ("Compensation_Data", "pay for"), ("Worker_Status_Data", "status for"), ("Personal_Data", "name for"), ("Organization_Data", "supervisory organization for"),
])
@pytest.mark.parametrize("everyone", [True, False])
def test_missing_sections_stop_the_load(monkeypatch, section, label, everyone):
    original = mock._worker_xml

    def without(node, worker):
        original(node, worker)
        if everyone or worker["worker_id"] == "21013":
            for found in list(node.iter(f"{{{WD}}}{section}")):
                found.getparent().remove(found)
    monkeypatch.setattr(mock, "_worker_xml", without)
    with pytest.raises(IncompleteData) as exc:
        client().workers()
    assert f"{label} {134 if everyone else 1} of 134" in str(exc.value)


def test_one_worker_without_a_pay_group_is_fine_but_nobody_is_not(monkeypatch):
    original, only = mock._worker_xml, {"21013"}

    def without(node, worker):
        original(node, worker)
        if not only or worker["worker_id"] in only:
            last = list(node.iter(f"{{{WD}}}Worker_Organization_Data"))[-1]
            last.getparent().remove(last)
    monkeypatch.setattr(mock, "_worker_xml", without)
    assert next(w for w in client().workers() if w["worker_id"] == "21013")["pay_group"] is None
    only.clear()
    with pytest.raises(IncompleteData, match="pay group for 134 of 134"):
        client().workers()
