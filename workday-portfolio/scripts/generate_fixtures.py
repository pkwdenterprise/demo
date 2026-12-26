"""Builds the synthetic company in fixtures/v1. Same seed, same files. No real person is represented."""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "v1"
R = random.Random(20261221)

DEPARTMENTS = [  # id, name, parent org, cost center, titles, salary range
    ("ORG-ENG", "Engineering", "ORG-TECH", "CC-1100", ["Software Engineer", "Senior Software Engineer", "QA Engineer"], (92, 168), 34),
    ("ORG-DATA", "Data", "ORG-TECH", "CC-1200", ["Data Analyst", "Data Engineer"], (86, 150), 12),
    ("ORG-DES", "Design", "ORG-TECH", "CC-1300", ["Product Designer", "UX Researcher"], (82, 138), 8),
    ("ORG-FIN", "Finance", "ORG-GA", "CC-2100", ["Accountant", "Financial Analyst"], (68, 124), 12),
    ("ORG-PPL", "People", "ORG-GA", "CC-2200", ["HR Coordinator", "Recruiter"], (58, 104), 6),
    ("ORG-OPS", "Operations", "ORG-GA", "CC-2300", ["Operations Specialist", "Facilities Coordinator"], (52, 92), 14),
    ("ORG-SAL", "Sales", "ORG-GTM", "CC-3100", ["Account Executive", "Sales Development Rep"], (60, 132), 26),
    ("ORG-SUP", "Customer Support", "ORG-GTM", "CC-4150", ["Support Specialist", "Support Engineer"], (50, 88), 22),
]
LOCATIONS = ["Austin", "Chicago", "Denver", "Portland"]
FIRST = "Alex Jamie Robin Quinn Skyler Rowan Emerson Finley Parker Reese Sage Hayden Blake Drew Kendall Logan Micah Noel Peyton Shay Tatum Wren Ari Bellamy Corin Devon Ellis Frankie Gray Indigo".split()
LAST = "Abara Bianchi Castellan Dovrak Eriksen Farrow Galloway Hartono Iversen Jarrah Kowalik Lachance Moreau Nakato Olander Pereira Quigley Rosales Sandoval Tremaine Underhill Vasquez Wexler Yilmaz Zoric Ashdown Brightwell Calloway".split()
DEMO_DAY = date(2026, 12, 21)

workers, events = [], []


def add(name, title, dept, salary, hire, manager, location="Austin", term=None):
    d = next(x for x in DEPARTMENTS if x[0] == dept)
    w = {
        "worker_id": str(21001 + len(workers)), "name": name, "title": title, "department_id": dept, "department": d[1],
        "cost_center": d[3], "pay_group": "PG_BIWEEKLY_US", "location": location, "manager_id": manager,
        "hire_date": str(hire), "termination_date": str(term) if term else None, "annual_salary": f"{salary}.00",
    }
    workers.append(w)
    return w


def event(worker, kind, when, **detail):
    events.append({"event_id": f"EVT-{5001 + len(events)}", "worker_id": worker["worker_id"], "type": kind, "effective_date": when, "detail": detail})


# People used by the demo stories. Ids are assigned in order from 21001.
ceo = add("Morgan Reyes", "Chief People Officer", "ORG-PPL", 214000, date(2018, 3, 5), None)
avery = add("Avery Chen", "Payroll Specialist", "ORG-FIN", 83200, date(2020, 6, 15), None)
sam = add("Sam Okafor", "HR Analyst", "ORG-PPL", 87600, date(2021, 9, 7), ceo["worker_id"])
riley = add("Riley Novak", "HRIS Administrator", "ORG-PPL", 109200, date(2019, 11, 4), ceo["worker_id"])
dana = add("Dana Whitfield", "Engineering Manager", "ORG-ENG", 187200, date(2019, 2, 11), ceo["worker_id"])
casey = add("Casey Lindqvist", "Software Engineer", "ORG-ENG", 118300, date(2023, 4, 17), dana["worker_id"])
heads = {"ORG-ENG": dana, "ORG-PPL": ceo}
for dept, name, title, pay in [
    ("ORG-DATA", "Imani Fairbanks", "Director of Data", 179400), ("ORG-DES", "Lior Santangelo", "Design Director", 166400),
    ("ORG-FIN", "Harper Osei", "Finance Director", 171600), ("ORG-OPS", "Noor Castellanos", "Operations Manager", 122200),
    ("ORG-SAL", "Kit Marchetti", "Sales Director", 163800), ("ORG-SUP", "Jules Adeyemi", "Support Manager", 114400),
]:
    heads[dept] = add(name, title, dept, pay, date(2019, 5, 6), ceo["worker_id"])
avery["manager_id"] = heads["ORG-FIN"]["worker_id"]

story = {}
def scene(key, name, title, dept, salary, hire, **kw):
    story[key] = add(name, title, dept, salary, hire, heads[dept]["worker_id"], **kw)
    return story[key]


scene("net_drop", "Jordan Ellis", "Senior Software Engineer", "ORG-ENG", 104000, date(2021, 1, 11))
scene("net_mismatch", "Taylor Brandt", "Account Executive", "ORG-SAL", 78000, date(2022, 8, 1), location="Chicago")
scene("retro", "Remy Halloran", "Support Specialist", "ORG-SUP", 62400, date(2022, 2, 14), location="Denver")
scene("stale_salary", "Priyanka Desrosiers", "Data Engineer", "ORG-DATA", 98800, date(2021, 7, 19), location="Portland")
scene("typo_salary", "Oakley Brennan", "Financial Analyst", "ORG-FIN", 87100, date(2020, 10, 5))
scene("missing_payroll", "Zephyr Almeida", "Support Specialist", "ORG-SUP", 57200, date(2026, 12, 7), location="Denver")
scene("duplicate_payroll", "Marlowe Tanaka", "Recruiter", "ORG-PPL", 71500, date(2023, 1, 23))
scene("unmapped_group", "Sasha Verhoeven", "Operations Specialist", "ORG-OPS", 65000, date(2021, 5, 3), location="Chicago")
scene("hire_date", "Lennox Baptiste", "Accountant", "ORG-FIN", 76700, date(2024, 3, 11))
scene("bad_id", "Ximena Thorsen", "UX Researcher", "ORG-DES", 97500, date(2022, 6, 27), location="Portland")
scene("stale_benefit", "Phoenix Marlow", "Data Analyst", "ORG-DATA", 91000, date(2023, 9, 18), location="Chicago")
scene("missing_benefit", "Emery Kaplan", "Sales Development Rep", "ORG-SAL", 62400, date(2025, 2, 3), location="Denver")
scene("same_name_a", "Jordan Lee", "Support Engineer", "ORG-SUP", 81900, date(2022, 4, 4), location="Austin")
scene("same_name_b", "Jordan Lee", "Account Executive", "ORG-SAL", 104000, date(2022, 4, 4), location="Chicago")
scene("term_paid", "Dakota Reinholt", "Facilities Coordinator", "ORG-OPS", 59800, date(2020, 8, 24), term=date(2026, 11, 20))
scene("term_covered", "Ainsley Moreno", "Account Executive", "ORG-SAL", 96200, date(2021, 3, 15), location="Chicago", term=date(2026, 10, 30))

used = {w["name"] for w in workers}
for dept, _, _, _, titles, (low, high), size in DEPARTMENTS:
    while sum(w["department_id"] == dept for w in workers) < size:
        name = f"{R.choice(FIRST)} {R.choice(LAST)}"
        if name in used:
            continue
        used.add(name)
        hire = date(2018, 6, 1) + timedelta(days=R.randrange(0, 3000))
        salary = round(R.randrange(low, high) * 1000 / 26 / 10) * 260  # divides evenly into 26 pay periods
        term = None
        if R.random() < 0.17:
            left = date(2025, 7, 1) + timedelta(days=R.randrange(0, 500))
            term = left if left > hire + timedelta(days=60) else None
        add(name, R.choice(titles), dept, salary, hire, heads[dept]["worker_id"], R.choice(LOCATIONS), term)

for w in workers:
    event(w, "hire", w["hire_date"], annual_salary=w["annual_salary"])
    if w["termination_date"]:
        event(w, "termination", w["termination_date"], reason="Voluntary" if R.random() < 0.7 else "Involuntary")

event(story["net_drop"], "unpaid_leave", "2026-12-07", days=3, hours=24)
event(story["net_drop"], "benefit_change", "2026-12-01", component="Health insurance", old="120.00", new="205.00", reason="Added a dependent")
event(story["stale_salary"], "comp_change", "2026-11-30", old_annual="93600.00", new_annual="98800.00", reason="Promotion")
event(story["stale_benefit"], "comp_change", "2026-11-02", old_annual="85800.00", new_annual="91000.00", reason="Merit increase")

# ---- payroll results: two periods. Tax lines are made-up flat rates, not a tax calculation ----
PERIODS = [("2026-25", "2026-11-16", "2026-11-29", "2026-12-04"), ("2026-26", "2026-11-30", "2026-12-13", "2026-12-18")]


def money(c):
    return f"{'-' if c < 0 else ''}{abs(c) // 100}.{abs(c) % 100:02d}"


pay = []
for w in workers:
    for i, (period, start, end, paid) in enumerate(PERIODS):
        if w["hire_date"] > start or (w["termination_date"] and w["termination_date"] < end):
            continue
        base = int(w["annual_salary"][:-3]) * 100 // 26
        if w is story["stale_salary"]:
            base = 9360000 // 26  # payroll was never told about the raise
        lines = [["Base pay", "earning", base, 80], ["Federal withholding", "tax", -base * 16 // 100, None],
                 ["Social Security and Medicare", "tax", -base * 765 // 10000, None], ["State withholding", "tax", -base * 35 // 1000, None],
                 ["Health insurance", "deduction", -12000, None], ["Retirement 401(k)", "deduction", -base * 4 // 100, None]]
        gap = 0
        if w is story["net_drop"]:
            lines[5][2] = -16000
            if i == 1:
                lines[0][2:] = [280000, 56]
                lines[1][2], lines[2][2], lines[3][2], lines[4][2] = -29000, -21420, -9680, -20500
        if w is story["retro"] and i == 1:
            lines.append(["Retro pay", "earning", 31500, None])
        if w is story["net_mismatch"] and i == 1:
            gap = -15000
        pay.append({
            "result_id": f"PAY-{period}-{w['worker_id']}", "worker_id": w["worker_id"], "period": period, "start_date": start, "end_date": end,
            "payment_date": paid, "reported_net": money(sum(x[2] for x in lines) + gap),
            "national_id": f"900-{R.randrange(10, 99)}-{R.randrange(1000, 9999)}", "bank_account": f"00{R.randrange(10**8, 10**9)}",
            "lines": [{"component": c, "category": k, "amount": money(a), "hours": h} for c, k, a, h in lines],
        })

# ---- external payroll and benefits files, each in its own dialect ----
payroll_rows, benefit_rows, expected = [], [], []
us = lambda iso: date.fromisoformat(iso).strftime("%m/%d/%Y")  # noqa: E731
for w in workers:
    key = next((k for k, v in story.items() if v is w), None)
    active = w["termination_date"] is None
    if not active and key not in ("term_paid", "term_covered") and R.random() < 0.6:
        continue
    first, last = w["name"].split(" ", 1)
    annual = int(w["annual_salary"][:-3])
    row = {"EMP_NO": f"E00{w['worker_id']}", "EMP_NAME": f"{last.upper()}, {first.upper()}", "HIRE_DT": us(w["hire_date"]), "STATUS": "A" if active else "T",
           "PAY_GRP": "BW1", "RATE": f"{annual / 26:,.2f}", "RATE_BASIS": "BIWEEKLY"}
    if key == "stale_salary":
        row["RATE"] = "3,600.00"
        expected.append(["salary_mismatch", w["worker_id"], "payroll"])
    if key == "typo_salary":
        row.update(RATE="81,700.00", RATE_BASIS="ANNUAL")
        expected.append(["salary_mismatch", w["worker_id"], "payroll"])
    if key == "unmapped_group":
        row["PAY_GRP"] = "BWX"
        expected.append(["unmapped_code", w["worker_id"], "payroll"])
    if key == "hire_date":
        row["HIRE_DT"] = "11/03/2024"
        expected.append(["hire_date_mismatch", w["worker_id"], "payroll"])
    if key == "bad_id":
        row["EMP_NO"] = "E00" + w["worker_id"].replace("0", "O")
        expected.append(["unmatched_id", w["worker_id"], "payroll"])
    if key == "term_paid":
        row["STATUS"] = "A"
        expected.append(["terminated_but_active", w["worker_id"], "payroll"])
    if key == "missing_payroll":
        expected.append(["missing_record", w["worker_id"], "payroll"])
    else:
        payroll_rows.append(row)
    if key == "duplicate_payroll":
        payroll_rows.append(dict(row))
        expected.append(["duplicate_record", w["worker_id"], "payroll"])

    covered = active or key == "term_covered"
    if key == "missing_benefit":
        expected.append(["missing_record", w["worker_id"], "benefits"])
    elif covered:
        b = {"member_id": w["worker_id"], "member_name": w["name"], "plan": R.choice(["MED-PPO", "MED-HDHP"]),
             "coverage_start": date.fromisoformat(w["hire_date"]).strftime("%d-%b-%Y"), "benefit_salary": f"{annual}", "status": "ENROLLED"}
        if key == "stale_benefit":
            b["benefit_salary"] = "85800"
            expected.append(["salary_mismatch", w["worker_id"], "benefits"])
        if key == "term_covered":
            expected.append(["terminated_but_active", w["worker_id"], "benefits"])
        benefit_rows.append(b)
payroll_rows.append({"EMP_NO": "E0029999", "EMP_NAME": "VANTERPOOL, SLOANE", "HIRE_DT": "05/02/2022", "STATUS": "A", "PAY_GRP": "BW1", "RATE": "2,650.00", "RATE_BASIS": "BIWEEKLY"})
expected.append(["orphan_record", "29999", "payroll"])
R.shuffle(payroll_rows)

# ---- business processes ----
def step(id, name, owner, sla, *needs):
    return {"id": id, "name": name, "owner_role": owner, "sla_hours": sla, "depends_on": list(needs)}


definitions = [
    {"process": "Hire", "version": 3, "steps": [
        step("offer", "Offer accepted", "Recruiter", 24), step("hr_review", "HR partner review", "HR Partner", 48, "offer"),
        step("comp_approval", "Compensation approval", "Compensation Partner", 48, "hr_review"),
        step("background", "Background check", "External vendor", 120, "offer"),
        step("equipment", "Order equipment", "IT Support", 72, "hr_review"),
        step("payroll_setup", "Payroll setup", "Payroll Specialist", 48, "comp_approval"),
        step("day_one", "Confirm first day", "Manager", 24, "payroll_setup", "background", "equipment")]},
    {"process": "Hire", "version": 4, "steps": [
        step("offer", "Offer accepted", "Recruiter", 24), step("hr_review", "HR partner review", "HR Partner", 48, "offer"),
        step("comp_approval", "Compensation approval", "Finance Partner", 48, "hr_review"),
        step("background", "Background check", "External vendor", 120, "offer"),
        step("equipment", "Order equipment", "IT Support", 72, "hr_review"),
        step("payroll_setup", "Payroll setup", "Payroll Specialist", 48, "comp_approval"),
        step("welcome", "Send welcome note", "Recruiter", 72, "offer"),
        step("day_one", "Confirm first day", "Manager", 24, "payroll_setup", "background", "equipment")]},
    {"process": "Job change", "version": 2, "steps": [
        step("request", "Request submitted", "Manager", 24), step("hr_review", "HR partner review", "HR Partner", 48, "request"),
        step("comp_approval", "Compensation approval", "Compensation Partner", 48, "hr_review"),
        step("exec_approval", "Executive approval", "Department head", 72, "comp_approval"),
        step("update", "Update job record", "HR Coordinator", 24, "exec_approval")]},
    {"process": "Termination", "version": 1, "steps": [
        step("notice", "Notice recorded", "Manager", 24), step("access", "Remove system access", "IT Support", 8, "notice"),
        step("final_pay", "Final pay", "Payroll Specialist", 48, "notice"), step("exit", "Exit interview", "HR Partner", 72, "notice"),
        step("close", "Close record", "HR Coordinator", 24, "access", "final_pay", "exit")]},
]
instances = []


def instance(process, version, worker, name, *log):
    n = 301 + len(instances)
    instances.append({"instance_id": f"BP-{n}", "process": process, "version": version, "worker_id": worker["worker_id"], "subject": name,
                      "events": [{"event_id": f"BP-{n}-{i:02d}", "step": s, "action": a, "actor": who, "at": at} for i, (s, a, who, at) in enumerate(log, 1)]})


Z = story["missing_payroll"]
instance("Hire", 3, Z, "Onboarding for Zephyr Almeida",
    ("offer", "assigned", "Marlowe Tanaka", "2026-12-07T09:00"), ("offer", "completed", "Marlowe Tanaka", "2026-12-07T15:10"),
    ("hr_review", "assigned", "Sam Okafor", "2026-12-07T15:10"), ("background", "assigned", "ClearCheck (vendor)", "2026-12-07T15:10"),
    ("hr_review", "completed", "Sam Okafor", "2026-12-09T11:30"), ("comp_approval", "assigned", "Harper Osei", "2026-12-09T11:30"),
    ("equipment", "assigned", "Noor Castellanos", "2026-12-09T11:30"), ("background", "completed", "ClearCheck (vendor)", "2026-12-14T10:00"),
    ("equipment", "completed", "Noor Castellanos", "2026-12-11T16:45"))
instance("Hire", 3, story["missing_benefit"], "Rehire paperwork for Emery Kaplan",
    ("offer", "assigned", "Marlowe Tanaka", "2026-12-17T09:00"), ("offer", "completed", "Marlowe Tanaka", "2026-12-17T14:00"),
    ("hr_review", "assigned", "Sam Okafor", "2026-12-17T14:00"), ("background", "assigned", "ClearCheck (vendor)", "2026-12-17T14:00"),
    ("hr_review", "completed", "Sam Okafor", "2026-12-20T10:00"), ("comp_approval", "assigned", "Harper Osei", "2026-12-20T10:00"),
    ("equipment", "assigned", "Noor Castellanos", "2026-12-20T10:00"))
instance("Job change", 2, story["net_drop"], "Promotion for Jordan Ellis",
    ("request", "assigned", "Dana Whitfield", "2026-12-08T09:00"), ("request", "completed", "Dana Whitfield", "2026-12-08T09:30"),
    ("hr_review", "assigned", "Sam Okafor", "2026-12-08T09:30"), ("hr_review", "completed", "Sam Okafor", "2026-12-09T10:00"),
    ("comp_approval", "assigned", "Harper Osei", "2026-12-09T10:00"), ("comp_approval", "completed", "Harper Osei", "2026-12-10T13:00"))
instance("Job change", 2, story["same_name_a"], "Transfer for Jordan Lee",
    ("request", "assigned", "Jules Adeyemi", "2026-12-10T09:00"), ("request", "completed", "Jules Adeyemi", "2026-12-10T10:00"),
    ("hr_review", "assigned", "Sam Okafor", "2026-12-10T10:00"), ("hr_review", "sent_back", "Sam Okafor", "2026-12-11T15:00"),
    ("request", "assigned", "Jules Adeyemi", "2026-12-11T15:00"))
instance("Termination", 1, story["term_paid"], "Offboarding for Dakota Reinholt",
    ("notice", "assigned", "Noor Castellanos", "2026-11-18T09:00"), ("notice", "completed", "Noor Castellanos", "2026-11-18T09:20"),
    ("access", "assigned", "Riley Novak", "2026-11-18T09:20"), ("final_pay", "assigned", "Avery Chen", "2026-11-18T09:20"),
    ("exit", "assigned", "Sam Okafor", "2026-11-18T09:20"), ("exit", "completed", "Sam Okafor", "2026-11-20T14:00"),
    ("access", "completed", "Riley Novak", "2026-11-20T17:05"))
instance("Termination", 1, story["term_covered"], "Offboarding for Ainsley Moreno",
    ("notice", "assigned", "Kit Marchetti", "2026-10-26T09:00"), ("notice", "completed", "Kit Marchetti", "2026-10-26T09:30"),
    ("access", "assigned", "Riley Novak", "2026-10-26T09:30"), ("final_pay", "assigned", "Avery Chen", "2026-10-26T09:30"),
    ("exit", "assigned", "Sam Okafor", "2026-10-26T09:30"), ("final_pay", "completed", "Avery Chen", "2026-10-28T12:00"),
    ("exit", "completed", "Sam Okafor", "2026-10-29T12:00"), ("close", "assigned", "Marlowe Tanaka", "2026-10-30T09:00"),
    ("close", "completed", "Marlowe Tanaka", "2026-10-30T10:00"))

# ---- simulated security configuration ----
ALL = "ORG-ALL"
security = [{
    "orgs": [{"id": ALL, "name": "Larkfield Group", "parent": None}, {"id": "ORG-TECH", "name": "Product and Technology", "parent": ALL},
             {"id": "ORG-GA", "name": "Corporate", "parent": ALL}, {"id": "ORG-GTM", "name": "Go to Market", "parent": ALL}]
            + [{"id": d[0], "name": d[1], "parent": d[2]} for d in DEPARTMENTS],
    "groups": [
        {"id": "SG-MGR", "name": "Manager", "constrained": True, "broad": False,
         "members": [{"worker_id": h["worker_id"], "org": o} for o, h in heads.items() if h is not ceo]},
        {"id": "SG-HRP", "name": "HR Partner", "constrained": True, "broad": False, "members": [{"worker_id": sam["worker_id"], "org": "ORG-GTM"}]},
        {"id": "SG-COMP", "name": "Compensation Partner", "constrained": True, "broad": False, "members": [{"worker_id": heads["ORG-FIN"]["worker_id"], "org": ALL}]},
        {"id": "SG-PAY", "name": "Payroll Specialist", "constrained": False, "broad": False, "members": [{"worker_id": avery["worker_id"], "org": None}]},
        {"id": "SG-CONTRACT", "name": "Contingent Restrictions", "constrained": False, "broad": False, "members": [{"worker_id": heads["ORG-SUP"]["worker_id"], "org": None}]},
        {"id": "SG-ADMIN", "name": "HR Administrator", "constrained": False, "broad": True, "members": [{"worker_id": ceo["worker_id"], "org": None}]}],
    "policies": [
        {"id": "DP-01", "domain": "Worker profile", "group": "SG-MGR", "actions": ["view"], "effect": "allow"},
        {"id": "DP-02", "domain": "Worker profile", "group": "SG-HRP", "actions": ["view", "modify"], "effect": "allow"},
        {"id": "DP-03", "domain": "Worker profile", "group": "SG-ADMIN", "actions": ["view", "modify"], "effect": "allow"},
        {"id": "DP-04", "domain": "Compensation", "group": "SG-COMP", "actions": ["view", "modify"], "effect": "allow"},
        {"id": "DP-05", "domain": "Compensation", "group": "SG-MGR", "actions": ["view"], "effect": "allow"},
        {"id": "DP-06", "domain": "Compensation", "group": "SG-ADMIN", "actions": ["view", "modify"], "effect": "allow"},
        {"id": "DP-07", "domain": "Compensation", "group": "SG-CONTRACT", "actions": ["view", "modify"], "effect": "deny"},
        {"id": "DP-08", "domain": "Payroll results", "group": "SG-PAY", "actions": ["view", "modify"], "effect": "allow"},
        {"id": "DP-09", "domain": "Payroll results", "group": "SG-ADMIN", "actions": ["view"], "effect": "allow"},
        {"id": "DP-10", "domain": "Time off", "group": "SG-MGR", "actions": ["view", "modify"], "effect": "allow"},
        {"id": "DP-11", "domain": "Time off", "group": "SG-HRP", "actions": ["view"], "effect": "allow"}],
}]

# ---- integration runs ----
def export(run, *rows):
    body = "".join(
        f"\n  <Worker>\n    <EmployeeID>{i}</EmployeeID>\n    <HireDate>{h}</HireDate>\n    <CostCenter>{c}</CostCenter>\n    <PayGroup>BW1</PayGroup>\n    <WorkerType>Regular</WorkerType>\n    <AnnualSalary>{s}</AnnualSalary>\n  </Worker>"
        for i, h, c, s in rows)
    return f'<WorkerExport xmlns="urn:larkfield:worker-export" run="{run}">{body}\n</WorkerExport>'


def as_row(w, cc=None, hire=None):
    return (w["worker_id"], hire or w["hire_date"], cc or w["cost_center"], w["annual_salary"])


remy, jl, tb = story["retro"], story["same_name_a"], story["net_mismatch"]
runs = []


def run(name, at, status, body, *log):
    n = 701 + len(runs)
    corr = f"corr-{n}-{R.randrange(16**6):06x}"
    runs.append({"run_id": f"INT-{n}", "name": name, "started_at": at, "correlation_id": corr, "mapping_version": 7,
                 "http_status": status, "response": body[1], "payload": body[0],
                 "logs": [{"log_id": f"INT-{n}-L{i}", "correlation_id": corr, "at": f"{at}:{i * 2:02d}", "message": m} for i, m in enumerate(log, 1)]})


ok = export("ok", as_row(remy), as_row(tb))
run("Worker export to payroll vendor", "2026-12-18T02:00", 422,
    (export("INT-701", as_row(tb), as_row(remy, "CC-4100"), as_row(jl, "CC-4100")),
     '{"accepted":false,"errors":["Invalid reference: CostCenter CC-4100 for EmployeeID 21015"]}'),
    "Loaded mapping table version 7", "POST /imports Authorization: Bearer eyJhbGciOi.demo.9f2c1a77", "Vendor rejected file: invalid reference ID in CostCenter")
run("Worker export to payroll vendor", "2026-12-17T02:00", 503, (ok, "upstream connect error"),
    "POST /imports", "HTTP 503 from vendor gateway after 30s", "Retries exhausted (3 of 3)")
run("Worker export to payroll vendor", "2026-12-16T02:00", 401, (ok, '{"error":"token expired or invalid"}'),
    "Using credential client_id=larkfield api_key=sk-demo-55aa21", "HTTP 401: token expired at 2026-12-15T23:59:59Z")
run("Worker export to payroll vendor", "2026-12-15T02:00", 429, (ok, '{"error":"rate limit exceeded"}'),
    "POST /imports", "HTTP 429 Retry-After: 120")
run("Worker export to payroll vendor", "2026-12-14T02:00", 422,
    (export("INT-705", as_row(remy, hire="02/14/2022")), '{"accepted":false,"errors":["schema validation failed"]}'),
    "Loaded mapping table version 7", "Vendor rejected file: schema validation failed")
run("Inbound pay change load", "2026-12-13T04:00", 500,
    (ok, "<faultcode>SOAP-ENV:Client.validationError</faultcode><faultstring>Validation error occurred. The effective date is before the hire date.</faultstring>"),
    "Submitting 1 change", "SOAP fault: Client.validationError")
run("Worker export to payroll vendor", "2026-12-12T02:00", 520, (ok, "0x8F undefined"),
    "POST /imports", "Unexpected response, no further detail")

OUT.mkdir(parents=True, exist_ok=True)
for name, rows in {"workers": workers, "worker_events": events, "pay_results": pay, "bp_definitions": definitions, "bp_instances": instances,
                   "security_config": security, "integration_runs": runs, "expected_discrepancies": sorted(expected)}.items():
    text = "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n"
    (OUT / f"{name}.json").write_text(text)
for name, rows in {"payroll_vendor": payroll_rows, "benefits_vendor": benefit_rows}.items():
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
print(len(workers), "workers,", sum(w["termination_date"] is None for w in workers), "active;", len(expected), "seeded discrepancies")
