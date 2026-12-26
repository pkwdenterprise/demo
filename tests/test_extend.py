"""The simulated Extend examples: each app's story from start to finish, and who is refused what."""
import json

import pytest
import yaml
from conftest import APPROVER, EMPLOYEE, HRIS, MANAGER, PAYROLL
from fastapi.testclient import TestClient
from simulator import design
from simulator.server import Simulator, create_app

from mock_workday.server import create_app as create_mock
from portfolio.context import build

HR, FINANCE, EQUIPMENT, KIT, JULES, ELLIS, REMY, IMANI, QUINN, SPECIALIST = "21003", "21009", "21010", "21011", "21012", "21013", "21015", "21007", "21036", "21083"
FOLDERS = sorted(design.ROOT.glob("[0-9][0-9]-*"))


@pytest.fixture
def sim():
    return Simulator(build(TestClient(create_mock()), ":memory:"))


@pytest.fixture
def go(sim):
    """go(app, person, action, **values) posts. go(app, person, screen=..., rec=...) reads."""
    with TestClient(create_app(sim), base_url="http://localhost") as client:
        def call(app, who, do=None, /, *, status=200, screen=None, rec=None, **values):
            head = {"X-Demo-User": who}
            if do:
                r = client.post(f"/api/apps/{app}/{do}", json=values, headers=head)
            else:
                r = client.get(f"/api/apps/{app}", params={k: v for k, v in (("screen", screen), ("rec", rec)) if v}, headers=head)
            assert r.status_code == status, r.text
            return r.json()
        call.client = client
        yield call


def decide(go, sim, app, who, yes=True, note=None, status=200):
    event = sim.apps[app].mine(who)[0]["id"] if status == 200 else sim.apps[app].events()[-1]["id"]
    return go(app, who, "decide", event=event, decision="approve" if yes else "decline", note=note, status=status)


def all_text(x):
    return json.dumps(x)


# ---- designs ----
def test_there_are_ten_and_each_has_every_part():
    designs = [design.load(f) for f in FOLDERS]
    assert [d["number"] for d in designs] == list(range(1, 11))
    for d in designs:
        assert d["objects"] and d["screens"] and d["security"] and d["confirm"] and (d["processes"] or d["no_process"]), d["name"]
        assert all(c["ok"] for c in d["checks"]), d["name"]


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda f: f.name)
def test_design_files_are_clean_and_in_step(folder):
    def walk(x):
        if isinstance(x, dict):
            assert None not in x.values(), f"text cut off by an unquoted comma: {x}"
            [walk(v) for v in x.values()]
        elif isinstance(x, list):
            [walk(v) for v in x]
    walk(yaml.safe_load((folder / "design.yaml").read_text()))
    text = (folder / "DESIGN.md").read_text()
    assert text == design.markdown(design.load(folder)), "run: python extend-examples/run.py --write-designs"
    assert "**Simulated.**" in text


def test_design_checks_catch_mistakes():
    d = design.load(FOLDERS[0])
    bad = json.loads(json.dumps(d))
    bad["objects"][0]["fields"] += [{"name": f"w{i}", "label": "x", "type": "SINGLE_INSTANCE", "target": "WORKER"} for i in range(26)]
    bad["security"][0]["scope"] = "self:question.worker.manager"
    bad["domains"].append({"name": "Unused", "protects": "nothing"})
    failed = " ".join(c["rule"] for c in design.check(bad) if not c["ok"])
    for expected in ("Links to other objects", "Links to delivered", "Row security", "secured by a domain"):
        assert expected in failed


# ---- every screen ----
def test_every_person_can_open_their_screens_and_no_others(go, sim):
    for id, app in sim.apps.items():
        everyone = {s["id"] for s in app.design["screens"]}
        for who in sim.people:
            allowed = {s["id"] for s in app.screens(who)}
            for screen in everyone:
                go(id, who, screen=screen, status=200 if screen in allowed else 403)


def test_unknown_people_records_and_actions_are_refused(go):
    go("equipment-tracking", "99999", status=403)
    go("equipment-tracking", EQUIPMENT, "nonsense", status=404)
    go("equipment-tracking", EQUIPMENT, "_no_laptop", status=404)
    go("no-such-app", EMPLOYEE, status=404)
    go("pay-question-helper", EMPLOYEE, screen="questions", rec="PQ-999", status=404)


def test_the_simulated_label_is_everywhere(go):
    s = go.client.get("/api/session").json()
    assert "not built with Workday Extend" in s["note"]
    assert "Simulated" in go.client.get("/extend.js").text


# ---- 1 pay question ----
def test_pay_question_story(go, sim):
    app = "pay-question-helper"
    page = go(app, ELLIS)
    assert "$800.00" in all_text(page)
    go(app, ELLIS, "ask", evidence=[], question="Why?", status=400)
    go(app, ELLIS, "ask", evidence=["0", "2"], question="I only took two days.")
    go(app, ELLIS, "ask", evidence=["0"], question="Again", status=400)
    page = go(app, PAYROLL, screen="queue")
    proof = sim.apps[app].rows("Pay question evidence")
    assert len(proof) == 2 and proof[0]["statement"] in all_text(page)
    go(app, EMPLOYEE, screen="questions", rec="PQ-101", status=403)
    go(app, MANAGER, screen="questions", rec="PQ-101", status=403)
    go(app, ELLIS, "reply", id="PQ-101", reply="Fixed it myself", status=400)
    go(app, PAYROLL, "reply", id="PQ-101", reply="You're right. One day will be paid back.")
    go(app, ELLIS, "reopen", id="PQ-101")
    assert sim.apps[app].row("Pay question", "PQ-101")["status"] == "With payroll"
    go(app, PAYROLL, "reply", id="PQ-101", reply="It's in your next payslip.")
    go(app, ELLIS, "close", id="PQ-101")
    assert sim.apps[app].row("Pay question", "PQ-101")["status"] == "Closed"
    go(app, EMPLOYEE, "ask", evidence=["0"], question="Nothing changed", status=400)


# ---- 2 stuck requests ----
def test_reminder_story(go, sim):
    app = "stuck-request-tracker"
    page = go(app, JULES)
    assert "Zephyr Almeida" in all_text(page) and "Emery Kaplan" not in all_text(page) and "Harper Osei" in all_text(page)
    go(app, JULES, "remind", request="BP-301")
    go(app, JULES, "remind", request="BP-301", status=400)
    go(app, KIT, "remind", request="BP-301", status=403)
    go(app, KIT, screen="requests", rec="BP-301", status=403)
    go(app, HR, screen="requests", rec="BP-301")
    go(app, HR, "remind", request="BP-305", status=403)  # an offboarding isn't a hire or a transfer
    assert "Jules Adeyemi" in all_text(go(app, FINANCE, screen="inbox")["blocks"])
    assert "Zephyr" not in all_text(go(app, EMPLOYEE, screen="inbox")["blocks"])
    go(app, MANAGER, "remind", request="BP-303")  # nobody has it, so the administrator is asked
    assert sim.apps[app].rows("Request reminder")[-1]["sent_to"] == HRIS


# ---- 3 access preview ----
def test_access_story(go, sim):
    app, ask = "access-request-preview", {"action": "view", "data": "Compensation", "record_for": "21014", "until": "2027-01-31", "reason": "Pay review"}
    go(app, MANAGER, "preview", **{**ask, "until": "2026-01-01"}, status=400)
    rec = go(app, MANAGER, "preview", **ask)["go"][1]
    options = sim.apps[app]._check(sim.apps[app].row("Access request", rec))["options"]
    broad = next(o for o in options if o["broad"])
    go(app, MANAGER, "submit", id=rec, change=broad["id"], status=400)
    go(app, EMPLOYEE, "submit", id=rec, change=options[0]["id"], status=403)
    go(app, APPROVER, screen="approve", rec=rec, status=403)  # nothing is assigned to them yet
    go(app, MANAGER, "submit", id=rec, change=options[0]["id"])
    row = sim.apps[app].row("Access request", rec)
    assert row["records_opened"] == options[0]["new_records"] == 26
    decide(go, sim, app, MANAGER, status=403)
    decide(go, sim, app, HRIS)
    go(app, HRIS, "apply", id=rec, status=400)  # over 20 records, so an executive decides first
    decide(go, sim, app, APPROVER)
    go(app, HRIS, "apply", id=rec)
    again = go(app, MANAGER, "preview", **ask)["go"][1]
    assert "already have this access" in all_text(go(app, MANAGER, screen="request", rec=again))
    go.client.post("/api/reset", json={}, headers={"X-Demo-User": MANAGER})
    assert not sim.apps[app].rows("Access request")
    fresh = go(app, MANAGER, "preview", **ask)["go"][1]
    assert "already have this access" not in all_text(go(app, MANAGER, screen="request", rec=fresh))


# ---- 4 corrections ----
def test_correction_story(go, sim):
    app = "data-correction-queue"
    a = sim.apps[app]
    assert len(a.rows("Data correction")) == 12
    fix = next(r for r in a.rows("Data correction") if r["finding"] == "payroll-salary_mismatch-21016")
    unknown = next(r for r in a.rows("Data correction") if r["fix"].startswith("Investigate"))
    assert fix["annual_effect"] == 520000  # the fix raises pay at the vendor from $93,600 to $98,800
    go(app, HR, "prepare", id=fix["id"], note="ok", status=403)
    go(app, PAYROLL, "prepare", id=fix["id"], note="", status=400)
    go(app, PAYROLL, "prepare", id=unknown["id"], note="Looks fine", status=400)
    go(app, PAYROLL, "note", id=unknown["id"], note="Asked the vendor who this is")
    go(app, PAYROLL, "prepare", id=fix["id"], note="Checked the promotion letter")
    decide(go, sim, app, PAYROLL, status=403)
    event = a.mine(HR)[0]["id"]
    go(app, HR, "decide", event=event, decision="decline", note="", status=400)
    decide(go, sim, app, HR, yes=False, note="Attach the letter")
    assert a.row("Data correction", fix["id"])["status"] == "Needs rework"
    go(app, PAYROLL, "prepare", id=fix["id"], note="Letter dated Nov 30")
    decide(go, sim, app, HR)
    assert a.row("Data correction", fix["id"])["status"] == "Sent to vendor"
    assert "Sam Okafor" in all_text(go(app, HR, screen="sent"))
    for who in (EMPLOYEE, MANAGER, FINANCE):
        go(app, who, status=403)


# ---- 5 equipment ----
def test_equipment_story(go, sim):
    app = "equipment-tracking"
    a = sim.apps[app]
    out = [r for r in a.rows("Asset assignment", worker="21028") if not r["returned_on"]]
    assert len(out) == 3
    go(app, KIT, "collect", assignment=out[0]["id"])
    go(app, MANAGER, "collect", assignment=out[1]["id"], status=403)
    go(app, MANAGER, screen="leavers", rec="21028", status=403)
    go(app, KIT, "check_in", assignment=out[0]["id"], condition="Good", status=403)
    go(app, EQUIPMENT, "check_in", assignment=out[0]["id"], condition="Lost", status=400)
    go(app, EQUIPMENT, "check_in", assignment=out[0]["id"], condition="Good")
    assert a.row("Asset", out[0]["asset"])["status"] == "Available"
    go(app, EQUIPMENT, "assign", worker="21018", asset=out[0]["asset"])
    go(app, EQUIPMENT, "assign", worker=EMPLOYEE, asset=out[0]["asset"], status=400)  # no longer available
    free = a.rows("Asset", status="Available")[0]["id"]
    go(app, EQUIPMENT, "assign", worker="21028", asset=free, status=400)  # has left
    mine = next(r for r in a.rows("Asset assignment", worker=EMPLOYEE) if not r["confirmed_on"])
    go(app, MANAGER, "confirm", assignment=mine["id"], status=403)
    go(app, EMPLOYEE, "confirm", assignment=mine["id"])
    go(app, EQUIPMENT, "write_off", assignment=out[1]["id"], reason="No reply")
    go(app, EQUIPMENT, "check_in", assignment=out[1]["id"], condition="Good", status=400)
    decide(go, sim, app, FINANCE, yes=False, note="Try the courier first")
    assert a.row("Asset", out[1]["asset"])["status"] == "Assigned"
    go(app, EQUIPMENT, "write_off", assignment=out[1]["id"], reason="Courier found nobody")
    decide(go, sim, app, FINANCE)
    assert a.row("Asset", out[1]["asset"])["status"] == "Written off"


# ---- 6 certifications ----
def test_certification_story(go, sim):
    app = "certification-tracker"
    a = sim.apps[app]
    kinds = {t["name"]: t["id"] for t in a.rows("Certification type")}
    state = {n: a.coverage(i)["state"] for n, i in kinds.items()}
    assert state == {"Customer data handling": "Short within 30 days", "First aid responder": "Short now", "Payroll compliance": "Covered", "Secure development": "Covered"}
    before = a.coverage(kinds["Customer data handling"])["soon"]
    cert = a.rows("Worker certification", worker=REMY)[0]
    go(app, KIT, "remind", id=cert["id"], status=403)
    go(app, JULES, "remind", id=cert["id"])
    go(app, JULES, "remind", id=cert["id"], status=400)
    new = {"type": cert["type"], "number": "C1-555", "document": "renewal.pdf"}
    go(app, REMY, "renew", **new, issued="2026-12-31", status=400)
    go(app, REMY, "renew", **new, issued="2025-01-01", status=400)
    go(app, REMY, "renew", **new, issued="2026-12-15")
    assert a.coverage(kinds["Customer data handling"])["soon"] == before  # doesn't count until HR checks it
    decide(go, sim, app, REMY, status=403)
    decide(go, sim, app, HR)
    assert a.coverage(kinds["Customer data handling"])["soon"] == before + 1
    assert a.rows("Worker certification", worker=REMY)[-1]["expires"] == "2027-12-15"


# ---- 7 support cases ----
def test_support_case_confidentiality(go, sim):
    app = "return-to-work"
    a = sim.apps[app]
    secret = a.rows("Support case", worker=QUINN)[0]
    for who in sim.people:
        for s in a.screens(who):
            page = all_text(go(app, who, screen=s["id"]))
            if who != QUINN:
                assert "Wrist" not in page, (who, s["id"])
            if who == MANAGER:
                assert "dictation" in page or s["id"] == "mine"
                assert secret["kind"] not in page or s["id"] == "mine"
    assert "Fewer than 5" in all_text(go(app, HR, screen="totals"))
    go(app, MANAGER, screen="cases", status=403)
    assert not a.allows(SPECIALIST, "Support case", secret, "modify", "Case Health Details")
    # Asking for the open view directly doesn't skip the log.
    assert "Wrist" not in all_text(go(app, SPECIALIST, screen="cases", rec=f"{secret['id']}~open"))
    go(app, SPECIALIST, "open_health", id=secret["id"], reason="", status=400)
    where = go(app, SPECIALIST, "open_health", id=secret["id"], reason="Checking dates")["go"]
    assert "Wrist" in all_text(go(app, SPECIALIST, screen=where[0], rec=where[1]))
    assert "Checking dates" in all_text(go(app, QUINN, screen="mine"))
    go(app, HRIS, "open_health", id=secret["id"], reason="Curious", status=403)


def test_support_case_story(go, sim):
    app = "return-to-work"
    a = sim.apps[app]
    go(app, EMPLOYEE, "ask", kind="Adjustment to my current job", needed_from="2026-12-28", difficulty="Early starts", health_details="Sleep treatment", provider_note="")
    case = a.rows("Support case", worker=EMPLOYEE)[0]
    plan = {"id": case["id"], "adjustment": "Start at 10", "starts": "2026-12-28", "review_on": "2027-02-15"}
    go(app, SPECIALIST, "propose", **{**plan, "review_on": "2026-12-01"}, status=400)
    assert not a.rows("Work adjustment", case=case["id"])  # a refused action leaves nothing behind
    go(app, SPECIALIST, "propose", **plan)
    event = a.mine(MANAGER, case["id"])[0]["id"]
    go(app, MANAGER, "decide", event=event, decision="decline", note="We open at 9")
    assert a.row("Support case", case["id"])["status"] == "With case specialist"  # back to a person, not a dead end
    go(app, SPECIALIST, "propose", **{**plan, "adjustment": "Start at 10 on two days"})
    go(app, MANAGER, "decide", event=a.mine(MANAGER, case["id"])[0]["id"], decision="approve")
    decide(go, sim, app, EMPLOYEE)
    assert a.row("Support case", case["id"])["status"] == "Active plan"


# ---- 8 gigs ----
def test_gig_story(go, sim):
    app = "gig-board"
    a = sim.apps[app]
    go(app, EMPLOYEE, "apply", gig="GIG-101", why="I know the data well")
    go(app, EMPLOYEE, "apply", gig="GIG-101", why="Twice", status=400)
    go(app, EMPLOYEE, "apply", gig="GIG-102", why="Writing")
    go(app, EMPLOYEE, "apply", gig="GIG-103", why="Over the cap", status=400)
    go(app, IMANI, "apply", gig="GIG-101", why="My own", status=400)
    go(app, EMPLOYEE, "post", title="x", description="x", skills="x", hours=1, starts="2027-01-05", ends="2027-02-05", places=1, status=403)
    mine = a.rows("Gig application", gig="GIG-101", worker=EMPLOYEE)[0]
    go(app, IMANI, "decide", event=a.events(mine["id"])[0]["id"], decision="approve", status=403)  # their manager comes first
    go(app, MANAGER, "decide", event=a.events(mine["id"])[0]["id"], decision="approve")
    go(app, IMANI, "decide", event=a.events(mine["id"])[0]["id"], decision="approve")
    assert a.row("Gig", "GIG-101")["status"] == "Filled"
    other = a.rows("Gig application", gig="GIG-101", worker="21030")[0]
    go(app, IMANI, "decide", event=a.events(other["id"])[0]["id"], decision="approve", status=400)  # no places left
    go(app, MANAGER, "post", title="Test plan", description="Write it", skills="QA", hours="2", starts="2027-01-05", ends="2027-02-05", places="1")
    go(app, MANAGER, "post", title="Test plan", description="Write it", skills="QA", hours="2", starts="2027-01-05", ends="2027-01-05", places="1", status=400)
    assert len(a.rows("Gig")) == 4


# ---- 9 relocation ----
@pytest.mark.parametrize("people,home,finance", [("1", "Neither", False), ("4", "Own a home", True)])
def test_relocation_story(go, sim, people, home, finance):
    app = "relocation-request"
    a = sim.apps[app]
    ask = {"to_location": "Denver", "move_date": "2027-03-01", "household": people, "home": home, "temporary_days": "10", "reason": "New team"}
    go(app, EMPLOYEE, "estimate", **{**ask, "to_location": "Austin"}, status=400)
    go(app, EMPLOYEE, "estimate", **{**ask, "move_date": "2026-12-24"}, status=400)
    go(app, EMPLOYEE, "estimate", **{**ask, "household": "0"}, status=400)
    rec = go(app, EMPLOYEE, "estimate", **ask)["go"][1]
    r = a.row("Relocation request", rec)
    lines = a.rows("Relocation cost line", request=rec)
    assert sum(x["amount"] for x in lines) == r["estimate"] and (r["estimate"] > 1_000_000) == finance
    go(app, HR, "rate", id="RAT-101", amount="9999")
    assert a.row("Relocation request", rec)["estimate"] == r["estimate"]  # old estimates keep old rates
    go(app, EMPLOYEE, "rate", id="RAT-101", amount="1", status=403)
    go(app, EMPLOYEE, "submit", id=rec)
    decide(go, sim, app, MANAGER)
    decide(go, sim, app, HR)
    if finance:
        assert a.row("Relocation request", rec)["status"] == "With finance"
        decide(go, sim, app, FINANCE)
    assert a.row("Relocation request", rec)["status"] == "Approved"


def test_relocation_example_by_hand(sim):
    r = {"from_location": "Denver", "to_location": "Austin", "household": 2, "temporary_days": 30, "home": "Renting"}
    # 1,800 + 920 miles x 1.10 x 1.25 = 3,065. Travel 840. Housing 2,850. Lease 1,500.
    assert [x[2] for x in sim.apps["relocation-request"].lines(r)] == [306500, 84000, 285000, 150000]


# ---- 10 recognition ----
def test_recognition_budget_rules(go, sim):
    app = "recognition"
    a = sim.apps[app]
    give = lambda who, to, amount, status=200: go(app, who, "give", recipient=to, value="Teamwork", message="Thanks", amount=amount, status=status)  # noqa: E731
    give(EMPLOYEE, EMPLOYEE, "50", 400)
    give(EMPLOYEE, MANAGER, "50", 400)
    give(EMPLOYEE, "21035", "250.01", 400)
    give(EMPLOYEE, "21035", "5", 400)
    engineering = a.rows("Recognition budget", team="ORG-ENG")[0]
    left = a.balance(engineering)["left"]
    give(EMPLOYEE, ELLIS, "150")
    assert a.balance(engineering)["left"] == left - 15000  # held before approval
    give(EMPLOYEE, ELLIS, "100", 400)  # over the giver's limit
    page = go(app, MANAGER, screen="approve")
    assert "also gave Casey Lindqvist an award" in all_text(page)
    posts = len(a.rows("Recognition post"))
    event = next(e for e in a.mine(MANAGER) if e["starter"] == EMPLOYEE)["id"]
    go(app, MANAGER, "decide", event=event, decision="decline", note="Already covered")
    assert a.balance(engineering)["left"] == left and len(a.rows("Recognition post")) == posts  # released, never posted
    sales = a.rows("Recognition budget", team="ORG-SAL")[0]
    assert a.balance(sales)["left"] == 5000
    give(EMPLOYEE, "21014", "60", 400)  # more than Sales has left
    give(EMPLOYEE, "21014", "50")


def test_a_manager_cannot_approve_their_own_award(go, sim):
    app = "recognition"
    go(app, MANAGER, "give", recipient=EMPLOYEE, value="Craft", message="Great release", amount="100")
    step = sim.apps[app].open_step(sim.apps[app].events()[-1])
    assert step["owner"] == APPROVER
    assert "$" not in all_text(go(app, EMPLOYEE, screen="feed")["blocks"])


def test_actions_and_refusals_are_audited(go, sim):
    go("recognition", EMPLOYEE, screen="budgets", status=403)
    last = sim.ctx.audit.recent(1)[0]
    assert (last["actor"], last["action"], last["outcome"]) == (EMPLOYEE, "recognition.view", "denied")
    assert sim.ctx.audit.verify()["ok"]
