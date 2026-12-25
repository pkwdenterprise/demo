"""Negative authorization tests, approvals and the Workday client."""
import httpx
import pytest
from conftest import ANALYST, APPROVER, EMPLOYEE, HRIS, MANAGER, PAYROLL
from fastapi.testclient import TestClient

from mock_workday.server import create_app as create_mock
from wdkit.workday import Settings, WorkdayClient, WorkdayFault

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
    actions = ctx.policy.roles["approver"]["actions"]
    actions.append("propose.escalation")
    item = api(APPROVER, "POST", "/process/BP-301/escalate").json()
    assert api(APPROVER, "POST", f"/approvals/{item['id']}", {"approve": True}).status_code == 403


def test_approvals_list_is_limited_to_your_own(api):
    api(PAYROLL, "POST", "/reconcile/plan", {"findings": ["payroll-salary_mismatch-21016"]})
    assert api(ANALYST, "GET", "/approvals").json() == []
    assert len(api(APPROVER, "GET", "/approvals").json()) == 1


def test_reset_restores_the_starting_state(api, ctx):
    api(PAYROLL, "POST", "/reconcile/plan", {"findings": ["payroll-salary_mismatch-21016"]})
    assert api(HRIS, "POST", "/reset").status_code == 200
    assert ctx.approvals.list() == [] and ctx.audit.verify()["ok"]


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
