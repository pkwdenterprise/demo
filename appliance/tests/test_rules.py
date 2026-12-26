"""The ground rules, and what happens when something goes wrong."""
import httpx
import pytest
from conftest import AVERY, KIM, LENA, MORGAN, RILEY, SAM, TOKEN

from gateway.settings import require_https
from standins.company import GROUPS

GOOD = {"id": "AP-0123456789AB", "template": "remove_from_group", "worker_id": "30006", "due": "2026-12-23", "group": "payroll", "approved_by": AVERY}


def send(demo, body, token=TOKEN):
    return demo.to_gateway.request("POST", "/requests", json=body, headers={"Authorization": f"Bearer {token}"})


@pytest.mark.parametrize("change", [
    {"text": "Pay is 100,000"}, {"short_description": "x"}, {"template": "delete_everything"}, {"group": "admin"}, {"group": None},
    {"approved_by": None}, {"approved_by": "30006"}, {"approved_by": "anyone at all"}, {"id": "AP-0123^active=true"}, {"worker_id": "1^ORactive=true"}, {"due": "whenever"},
])
def test_the_gateway_refuses_anything_off_the_template(demo, change):
    assert send(demo, {**GOOD, **change}).status_code == 422
    assert demo.sn.tasks == []


def test_a_ticket_holds_only_the_template(demo):
    assert send(demo, GOOD).status_code == 200
    first = demo.sn.tasks[0]
    assert first["short_description"] == "Remove access from Tom Becker: Larkfield Payroll System"
    assert first["description"].split("\n") == ["Worker: Tom Becker", "Worker ID: 30006", "Action: Remove from group", "Group: Larkfield Payroll System",
                                                "Due: 2026-12-23", f"Approved by: {AVERY}", "Reference: AP-0123456789AB"]
    assert send(demo, GOOD).status_code == 200
    assert len(demo.sn.tasks) == 1  # sending it again doesn't make a second ticket


@pytest.mark.parametrize("path", ["/workers", "/status", "/access/30006", "/requests/AP-0123456789AB"])
def test_the_gateway_answers_only_the_core(demo, path):
    assert demo.to_gateway.request("GET", path).status_code == 401
    assert demo.to_gateway.request("GET", path, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert send(demo, GOOD, "wrong").status_code == 401


def test_only_listed_fields_come_in(demo):
    answer = demo.engine.gateway.workers()
    assert "location" in answer["dropped"] and all("location" not in w for w in answer["workers"])
    asked = b"".join(k["content"] for _, _, k in demo.to_workday.sent)
    assert b"Include_Compensation" not in asked  # pay is never requested


def test_the_gateway_shows_only_listed_groups(demo):
    demo.sn.members["30006"].add("Executive bonus committee")
    assert demo.engine.gateway.access("30006")["groups"] == ["building", "payroll", "staff"]


def test_logins_need_https():
    require_https("X", "https://dev1.service-now.com")
    require_https("X", "http://mock-workday:8081")
    for url in ("http://dev1.service-now.com", "http://10.0.0.5", "ftp://mock", "dev1.service-now.com"):
        with pytest.raises(RuntimeError):
            require_https("X", url)


def test_who_can_see_what(demo):
    demo.check()
    demo.event("hire")
    demo.event("move")
    demo.check()
    names = lambda who: {c["worker"]["name"].split()[0] for c in demo.call(who, "GET", "/cases").json()}  # noqa: E731
    assert names(MORGAN) == names(RILEY) == {"Maya", "Tom", "Priya"}
    assert names(AVERY) == {"Tom"}  # no longer Tom's manager, but owns the payroll access
    assert names(SAM) == {"Maya"}
    assert names(LENA) == {"Tom", "Priya"}
    maya = demo.case(MORGAN, "Maya")["id"]
    assert demo.call(AVERY, "GET", f"/cases/{maya}").status_code == 404
    for who in (KIM, None, "appliance", "nobody"):
        assert demo.call(who, "GET", "/cases").status_code == 403
    assert demo.call(LENA, "GET", "/log").status_code == 403


def test_nobody_approves_a_change_to_their_own_access(demo):
    demo.check()
    w = demo.tenant.workers[AVERY]
    w.jobs.append((demo.clock(), "Sales Manager", "ORG-SAL"))
    demo.check()
    step = demo.step(MORGAN, "Avery", "remove_from_group", "payroll")
    assert step["state"] == "stuck" and "Nobody is left" in step["detail"]
    assert demo.case(MORGAN, "Avery")["status"] == "open"
    assert demo.case(AVERY, "Avery") is None


def test_a_rejected_request_sends_nothing(demo):
    demo.check()
    demo.event("move")
    demo.check()
    demo.decide(AVERY, "Tom", "remove_from_group", "payroll", approve=False)
    demo.check()
    assert demo.step(MORGAN, "Tom", "remove_from_group", "payroll")["state"] == "rejected" and not demo.sn.tasks


def test_servicenow_down_then_back(demo):
    demo.check()
    demo.to_servicenow.down = True
    demo.event("move")
    assert "couldn't be reached" in demo.check()["problems"][0]
    assert demo.case(MORGAN, "Tom") is None
    demo.to_servicenow.down = False
    assert len(demo.check()["opened"]) == 1  # the move wasn't lost
    demo.to_servicenow.down = True
    assert demo.decide(AVERY, "Tom", "remove_from_group", "payroll").status_code == 200
    assert demo.step(MORGAN, "Tom", "remove_from_group", "payroll")["state"] == "ready"
    demo.to_servicenow.down = False
    demo.check()
    assert demo.step(MORGAN, "Tom", "remove_from_group", "payroll")["state"] == "sent" and len(demo.sn.tasks) == 1


def test_a_worker_left_out_is_not_a_leaver(demo):
    demo.check()
    tom = demo.tenant.workers.pop("30006")
    assert demo.check() == {"opened": [], "problems": []}
    assert "30006" in demo.engine.workers()
    demo.tenant.workers["30006"] = tom
    assert demo.check()["opened"] == []
    demo.tenant.workers = {MORGAN: demo.tenant.workers[MORGAN]}
    assert "far fewer" in demo.check()["problems"][0] and len(demo.engine.workers()) == 9


def test_a_skipped_or_missing_ticket_is_not_done(demo):
    demo.check()
    demo.event("hire")
    demo.check()
    demo.sn.tasks[0]["state"] = "7"
    demo.sn.tasks[1]["correlation_id"] = ""
    demo.check()
    details = [s["detail"] for s in demo.case(MORGAN, "Maya")["steps"] if s["state"] == "not_done"]
    assert details == ["The ticket was closed as skipped or incomplete.", "The ticket can't be found in ServiceNow."]


def test_live_checks_notice_a_broken_rule(demo, monkeypatch):
    demo.check()
    assert all(c["ok"] for c in demo.call(RILEY, "GET", "/checks").json())
    monkeypatch.setenv("WORKDAY_PASSWORD", "x")
    demo.engine.store.execute("ALTER TABLE worker ADD COLUMN annual_salary")
    demo.engine.store.execute("UPDATE audit SET outcome='ok' WHERE seq=(SELECT max(seq) FROM audit)")
    demo.engine.store.execute("UPDATE audit SET actor='someone' WHERE seq=1")
    assert [c["ok"] for c in demo.call(RILEY, "GET", "/checks").json()] == [True, False, False, True, False]


def test_the_demo_menu_is_not_a_login(demo):
    assert demo.http.get("/api/people", headers={"host": "appliance.example.com"}).status_code == 400
    demo.engine._set("connections", None)
    demo.engine.gateway.status = lambda: {"tenant": "a_real_company"}
    with pytest.raises(RuntimeError, match="isn't a login"):
        demo.check()


def test_a_sleeping_instance_is_explained(demo):
    demo.check()
    demo.to_servicenow.request = lambda *a, **k: httpx.Response(200, headers={"content-type": "text/html"}, text="Instance Hibernating")
    demo.event("move")
    assert "may be asleep" in demo.check()["problems"][0]


def test_the_model_sees_codes_and_cannot_invent(demo):
    class Model:
        name, sent = "test-model", ""

        def json(self, system, user):
            self.sent = user
            return {"statements": [{"kind": "fact", "text": "Tom has 99 warnings.", "cites": ["E1"]}]}

    demo.check()
    demo.event("move")
    demo.check()
    model = demo.http.app.state.explainer.model = Model()
    said = demo.case(MORGAN, "Tom")["explanation"]
    assert "Tom" not in model.sent and "Becker" not in model.sent and "30006" not in model.sent
    assert said["engine"] == "rules" and "99" not in str(said["statements"])


def test_groups_match_the_stand_in(demo):
    assert demo.call(MORGAN, "GET", "/session").json()["connections"] is None
    demo.check()
    assert demo.call(MORGAN, "GET", "/session").json()["connections"]["groups"] == GROUPS
