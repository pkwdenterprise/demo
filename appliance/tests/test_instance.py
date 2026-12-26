"""The tool that prepares a ServiceNow developer instance, against a small imitation of its tables."""
import itertools

import pytest

from standins.company import memberships
from standins.instance import Instance


class Reply:
    def __init__(self, status, result=None):
        self.status_code, self.headers, self.result = status, {"content-type": "application/json"}, result

    def json(self):
        return {"result": self.result}


class Tables:
    def __init__(self):
        self.rows, self.ids = {"sys_user": {}, "sys_user_group": {}, "sys_user_grmember": {}, "sc_task": {}}, itertools.count(1)

    def value(self, row, field):
        if "." not in field:
            return row.get(field, "")
        link, name = field.split(".")
        return self.rows[{"user": "sys_user", "group": "sys_user_group"}[link]][row[link]][name]

    def request(self, method, path, params=None, json=None, headers=None):
        table, _, sys_id = path.removeprefix("/api/now/table/").partition("/")
        rows = self.rows[table]
        if method == "POST":
            sys_id = f"id{next(self.ids)}"
            rows[sys_id] = {**json, "sys_id": sys_id}
            return Reply(201, rows[sys_id])
        if method == "PATCH":
            rows[sys_id].update(json)
            return Reply(200, rows[sys_id])
        if method == "DELETE":
            del rows[sys_id]
            return Reply(204)
        tests = [t.split("=", 1) for t in params["sysparm_query"].split("^")]
        found = [r for r in rows.values() if all(self.value(r, k) == v for k, v in tests)]
        return Reply(200, [{f: self.value(r, f) for f in params["sysparm_fields"].split(",")} for r in found])

    def held(self, worker_id):
        return {self.value(m, "group.name") for m in self.rows["sys_user_grmember"].values() if self.value(m, "user.employee_number") == worker_id}


def ticket(t, number, *lines):
    t.rows["sc_task"][number] = {"sys_id": number, "number": number, "state": "1", "description": "\r\n".join(lines)}


def test_setup_work_and_start_again():
    t = Tables()
    t.rows["sys_user"]["real"] = {"sys_id": "real", "employee_number": "", "active": "true"}
    tool = Instance(t)
    tool.setup()
    before = {k: len(v) for k, v in t.rows.items()}
    tool.setup()
    assert before == {k: len(v) for k, v in t.rows.items()}  # running it twice adds nothing
    assert len(t.held("30006")) == len(memberships()["30006"]) == 3

    ticket(t, "T1", "Worker ID: 30006", "Action: Remove from group", "Group: Larkfield Payroll System")
    ticket(t, "T2", "Worker ID: C4001", "Action: Close account")
    ticket(t, "T3", "Worker ID: 30010", "Action: Add to group", "Group: Larkfield Finance Ledger")
    tool.close("T1", False)
    assert "Larkfield Payroll System" in t.held("30006") and t.rows["sc_task"]["T1"]["state"] == "3"
    for number in ("T1", "T2", "T3"):
        tool.close(number, True)
    assert "Larkfield Payroll System" not in t.held("30006") and t.held("C4001") == set() and t.held("30010") == {"Larkfield Finance Ledger"}
    for m in [k for k, v in t.rows["sys_user_grmember"].items() if t.value(v, "user.employee_number") == "30010"]:
        del t.rows["sys_user_grmember"][m]
    tool.setup()
    assert {k: len(v) for k, v in t.rows.items() if k != "sc_task"} == {k: v for k, v in before.items() if k != "sc_task"}
    assert "real" in t.rows["sys_user"]


def test_it_leaves_other_tickets_alone():
    t = Tables()
    ticket(t, "T9", "Please reset my password")
    for number in ("T9", "missing"):
        with pytest.raises(SystemExit):
            Instance(t).close(number, True)
    assert t.rows["sc_task"]["T9"]["state"] == "1"
