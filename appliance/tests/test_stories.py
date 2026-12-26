"""The three case study examples, from the change in Workday to the proof."""
from conftest import AVERY, LENA, MORGAN, RILEY, SAM


def states(case):
    return {(s["template"], s["grp"]): s["state"] for s in case["steps"]}


def test_maya_joins(demo):
    demo.check()
    demo.event("hire")
    assert len(demo.check()["opened"]) == 1
    case = demo.case(MORGAN, "Maya")
    assert case["kind"] == "joiner" and case["worker"]["hire_date"] == "2026-12-28" and not case["at_risk"]
    assert states(case) == {("prepare_laptop", None): "sent", ("assign_training", None): "sent", ("add_to_group", "staff"): "waiting",
                            ("add_to_group", "building"): "waiting", ("add_to_group", "ledger"): "waiting"}
    # Two days before the first day, work is still open, so the manager sees it.
    demo.clock.forward(3)
    assert demo.case(SAM, "Maya")["at_risk"]
    for group, who in (("staff", RILEY), ("building", RILEY), ("ledger", SAM)):
        assert demo.decide(who, "Maya", "add_to_group", group).status_code == 200
    for s in demo.case(MORGAN, "Maya")["steps"]:
        demo.close(s["ticket"])
    demo.check()
    case = demo.case(MORGAN, "Maya")
    assert case["status"] == "done" and not case["at_risk"]
    assert demo.engine.gateway.access("30010") == {"exists": True, "active": True, "groups": ["building", "ledger", "staff"]}


def test_tom_moves(demo):
    demo.check()
    demo.event("move")
    demo.check()
    case = demo.case(MORGAN, "Tom")
    # Staff and building access stay. Only the difference is listed.
    assert states(case) == {("remove_from_group", "payroll"): "waiting", ("add_to_group", "crm"): "waiting"}
    text = " ".join(s["text"] for s in case["explanation"]["statements"])
    assert "moved from Payroll Specialist in Payroll to Account Executive in Sales" in text
    assert "still has access the new job doesn't need: payroll system" in text
    assert case["steps"][0]["approver"] == "Avery Chen"
    assert demo.decide(LENA, "Tom", "remove_from_group", "payroll").status_code == 403  # not the payroll owner
    assert demo.decide(AVERY, "Tom", "remove_from_group", "payroll").status_code == 200
    assert demo.case(AVERY, "Tom")["steps"][0]["state"] == "sent"  # still visible after deciding
    ticket = demo.step(MORGAN, "Tom", "remove_from_group", "payroll")["ticket"]

    # IT closes the ticket without doing the work. The appliance looks at the access, not the ticket.
    demo.close(ticket, work=False)
    demo.check()
    step = demo.step(MORGAN, "Tom", "remove_from_group", "payroll")
    assert step["state"] == "not_done" and "still there" in step["detail"]
    assert any(s["kind"] == "unresolved" and "still there" in s["text"] for s in demo.case(MORGAN, "Tom")["explanation"]["statements"])
    demo.sn.members["30006"].discard("Larkfield Payroll System")
    demo.check()
    assert demo.step(MORGAN, "Tom", "remove_from_group", "payroll")["state"] == "done"

    demo.decide(LENA, "Tom", "add_to_group", "crm")
    demo.close(demo.step(MORGAN, "Tom", "add_to_group", "crm")["ticket"])
    demo.check()
    assert demo.case(MORGAN, "Tom")["status"] == "done"


def test_priya_leaves(demo):
    demo.check()
    case = demo.case(LENA, "Priya")
    assert case["kind"] == "overdue" and case["can_answer"] and case["steps"] == [] and case["at_risk"]
    assert "no leaving date" in " ".join(s["text"] for s in case["explanation"]["statements"])
    path = f"/cases/{case['id']}/answer"
    assert demo.call(MORGAN, "POST", path, {"has_left": True}).status_code == 403  # only the manager is asked
    assert demo.call(AVERY, "POST", path, {"has_left": True}).status_code == 403
    assert demo.call(LENA, "POST", path, {"has_left": True}).status_code == 200
    assert demo.call(LENA, "POST", path, {"has_left": True}).status_code == 409
    assert states(demo.case(MORGAN, "Priya")) == {("close_account", None): "waiting", ("collect_equipment", None): "sent"}
    assert demo.decide(LENA, "Priya", "close_account").status_code == 403  # Lena asked for it
    assert demo.decide(RILEY, "Priya", "close_account").status_code == 200
    for s in demo.case(MORGAN, "Priya")["steps"]:
        demo.close(s["ticket"])
    demo.check()
    case = demo.case(MORGAN, "Priya")
    assert case["status"] == "done" and "Checked: the account is closed" in case["steps"][0]["detail"]
    assert "HR still needs" in case["note"]
    demo.event("end-contract")
    assert demo.check()["opened"] == []  # the same person leaving isn't a second case
    assert demo.case(MORGAN, "Priya")["note"] == "The leaving date is now in Workday."


def test_priya_is_still_here(demo):
    demo.check()
    case = demo.case(LENA, "Priya")
    demo.call(LENA, "POST", f"/cases/{case['id']}/answer", {"has_left": False})
    demo.check()
    case = demo.case(MORGAN, "Priya")
    assert case["status"] == "closed" and case["steps"] == [] and not demo.sn.tasks
    demo.event("end-contract")  # and later they do leave
    demo.check()
    assert demo.case(MORGAN, "Priya")["kind"] == "leaver"


def test_a_leaving_date_in_workday_settles_the_question(demo):
    demo.check()
    demo.event("end-contract")
    demo.check()
    case = demo.case(MORGAN, "Priya")
    assert case["status"] == "open" and states(case)[("close_account", None)] == "waiting"
    demo.check()
    assert len(demo.case(MORGAN, "Priya")["steps"]) == 2
