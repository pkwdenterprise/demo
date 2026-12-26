"""The invented company both stand-ins share. No real person is represented."""
from datetime import date, timedelta

TENANT = "larkfield_demo"
READER = ("isu_appliance", "reader-demo-only")  # may only read workers
HR = ("hr_operator", "hr-demo-only")  # plays the HR team, and is never given to the appliance

# Supervisory organization: name, manager
ORGS = {
    "ORG-PPL": ("People", "30001"), "ORG-PAY": ("Payroll", "30002"), "ORG-FIN": ("Finance", "30003"),
    "ORG-SAL": ("Sales", "30004"), "ORG-IT": ("IT", "30005"),
}
# id, name, title, organization, first day
STAFF = [
    ("30001", "Morgan Reyes", "Chief People Officer", "ORG-PPL", "2018-03-05"),
    ("30002", "Avery Chen", "Payroll Manager", "ORG-PAY", "2020-06-15"),
    ("30003", "Sam Okafor", "Finance Manager", "ORG-FIN", "2019-09-09"),
    ("30004", "Lena Fischer", "Sales Director", "ORG-SAL", "2017-05-02"),
    ("30005", "Riley Novak", "IT Service Manager", "ORG-IT", "2019-11-04"),
    ("30006", "Tom Becker", "Payroll Specialist", "ORG-PAY", "2021-02-01"),
    ("30007", "Jo Park", "Accountant", "ORG-FIN", "2022-08-22"),
    ("30008", "Kim Duarte", "Account Executive", "ORG-SAL", "2023-01-16"),
]
CONTRACTOR = ("C4001", "Priya Nair", "Sales Operations Contractor", "ORG-SAL", "2025-01-13")

# ServiceNow group: the name the appliance's settings refer to
GROUPS = {
    "staff": "Larkfield Staff Accounts", "building": "Larkfield Building Access", "payroll": "Larkfield Payroll System",
    "ledger": "Larkfield Finance Ledger", "crm": "Larkfield Sales CRM",
}
BY_ORG = {"ORG-PAY": ["payroll"], "ORG-FIN": ["ledger"], "ORG-SAL": ["crm"]}


def last_friday(today: date) -> date:
    return today - timedelta(days=(today.weekday() - 4) % 7 or 7)


def next_monday(today: date) -> date:
    return today + timedelta(days=7 - today.weekday())


def memberships() -> dict[str, list[str]]:
    """Who is in which ServiceNow group at the start."""
    return {w[0]: ["staff", "building", *BY_ORG.get(w[3], [])] for w in [*STAFF, CONTRACTOR]}
