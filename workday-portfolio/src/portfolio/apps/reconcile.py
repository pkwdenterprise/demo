"""1. Reconciliation: HR against the payroll and benefits vendors. Matching is on ID only, never on name."""
import csv
import io
import json
import re
from collections import Counter
from datetime import datetime

from wdkit.explain import Bundle, Statement
from wdkit.money import cents, fmt

from ..context import Context

SYSTEMS = {"payroll": "Payroll vendor", "benefits": "Benefits vendor"}
LABELS = {
    "salary_mismatch": "Salary doesn't match", "missing_record": "Missing from vendor", "orphan_record": "Not in HR",
    "duplicate_record": "Duplicate record", "terminated_but_active": "Terminated but still active",
    "unmapped_code": "Unknown code", "hire_date_mismatch": "Hire date doesn't match", "unmatched_id": "ID can't be matched",
}


def normalize_id(raw: str) -> str | None:
    match = re.fullmatch(r"(?:E00)?(\d{5})", raw.strip().upper())
    return match.group(1) if match else None


def normalize_date(raw: str) -> str:
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(raw.strip(), pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unrecognized date: {raw!r}")


def _vendor_records(ctx: Context) -> dict[str, list[dict]]:
    rules = ctx.config["mappings"]["reconciliation"]
    payroll = [
        {
            "raw_id": r["emp_no"], "id": normalize_id(r["emp_no"]),
            "name": " ".join(reversed(r["emp_name"].title().split(", "))),
            "hire_date": normalize_date(r["hire_dt"]), "active": r["status"] == "A",
            "salary": cents(r["rate"]) * rules["periods_per_year"][r["rate_basis"]],
            "code": r["pay_grp"], "pay_group": rules["pay_groups"].get(r["pay_grp"]),
            "source": f"{r['rate']} {r['rate_basis'].lower()}",
        }
        for r in ctx.store.query("SELECT * FROM payroll_vendor")
    ]
    benefits = [
        {
            "raw_id": r["member_id"], "id": normalize_id(r["member_id"]), "name": r["member_name"],
            "hire_date": normalize_date(r["coverage_start"]), "active": r["status"] == "ENROLLED",
            "salary": cents(r["benefit_salary"]), "code": None, "pay_group": None, "source": r["benefit_salary"],
        }
        for r in ctx.store.query("SELECT * FROM benefits_vendor")
    ]
    return {"payroll": payroll, "benefits": benefits}


def reconcile(ctx: Context) -> dict:
    tolerance = cents(ctx.config["mappings"]["reconciliation"]["salary_tolerance"])
    hr = {w["worker_id"]: w for w in ctx.store.query("SELECT * FROM worker")}
    findings, totals = [], []

    for system, records in _vendor_records(ctx).items():
        found: list[dict] = []

        def add(kind, worker_id, vendor=None, delta=0, _out=found, _system=system, **extra):
            _out.append({"kind": kind, "system": _system, "worker_id": worker_id, "vendor": vendor, "delta": delta, **extra})

        claimed = {r["id"] for r in records if r["id"] in hr}
        seen: Counter = Counter()
        rounding = matched = 0
        proposed: set[str] = set()
        for r in records:
            worker = hr.get(r["id"])
            if worker is None:
                paid = r["salary"] if r["active"] else 0
                if r["id"] is None:
                    # Only suggest a match when name and hire date single out one unclaimed worker.
                    options = [w["worker_id"] for w in hr.values()
                               if (w["name"], w["hire_date"]) == (r["name"], r["hire_date"]) and w["worker_id"] not in claimed]
                    guess = options[0] if len(options) == 1 else None
                    if guess:
                        proposed.add(guess)
                    add("unmatched_id", guess or r["raw_id"], r, paid - (hr[guess]["annual_salary"] if guess else 0), proposed=guess)
                else:
                    add("orphan_record", r["id"], r, paid)
                continue
            seen[r["id"]] += 1
            if seen[r["id"]] > 1:
                add("duplicate_record", r["id"], r, r["salary"] if r["active"] else 0)
                continue
            matched += 1
            if worker["status"] == "Terminated":
                if r["active"]:
                    add("terminated_but_active", r["id"], r, r["salary"])
                continue
            difference = r["salary"] - worker["annual_salary"]
            if abs(difference) > tolerance:
                add("salary_mismatch", r["id"], r, difference)
            else:
                rounding += difference
            if system == "payroll" and r["hire_date"] != worker["hire_date"]:
                add("hire_date_mismatch", r["id"], r)
            if r["code"] and r["pay_group"] is None:
                add("unmapped_code", r["id"], r)
        for worker_id, w in hr.items():
            if w["status"] == "Active" and not seen[worker_id] and worker_id not in proposed:
                add("missing_record", worker_id, None, -w["annual_salary"])

        hr_total = sum(w["annual_salary"] for w in hr.values() if w["status"] == "Active")
        vendor_total = sum(r["salary"] for r in records if r["active"])
        explained = sum(f["delta"] for f in found)
        totals.append({
            "system": system, "label": SYSTEMS[system], "matched": matched, "records": len(records),
            "hr_total": hr_total, "vendor_total": vendor_total, "difference": vendor_total - hr_total,
            "explained": explained, "rounding": rounding, "unexplained": vendor_total - hr_total - explained - rounding,
        })
        findings += found

    for f in findings:
        w = hr.get(f["worker_id"])
        f["id"] = f"{f['system']}-{f['kind']}-{f['worker_id']}"
        f["label"], f["system_label"] = LABELS[f["kind"]], SYSTEMS[f["system"]]
        f["name"] = w["name"] if w else f["vendor"]["name"]
        f["hr"] = {k: w[k] for k in ("worker_id", "name", "status", "hire_date", "termination_date", "annual_salary", "pay_group")} if w else None
        f["fix"] = _fix(f)
    findings.sort(key=lambda f: (-abs(f["delta"]), f["id"]))
    return {"totals": totals, "findings": findings}


def _fix(f: dict) -> dict:
    hr, v = f["hr"], f["vendor"]
    change = {
        "salary_mismatch": lambda: ("Update salary", fmt(v["salary"]), fmt(hr["annual_salary"])),
        "missing_record": lambda: ("Create record", "none", f"{hr['name']}, {fmt(hr['annual_salary'])}"),
        "orphan_record": lambda: ("Investigate before any change", v["raw_id"], "unknown"),
        "duplicate_record": lambda: ("Remove second record", "2 records", "1 record"),
        "terminated_but_active": lambda: ("End record", "active", f"ended {hr['termination_date']}"),
        "unmapped_code": lambda: ("Add code mapping", v["code"], hr["pay_group"]),
        "hire_date_mismatch": lambda: ("Update hire date", v["hire_date"], hr["hire_date"]),
        "unmatched_id": lambda: ("Correct ID" if f.get("proposed") else "Investigate before any change", v["raw_id"], f.get("proposed") or "unknown"),
    }[f["kind"]]()
    return dict(zip(("action", "from", "to"), change, strict=True))


def explain(ctx: Context, finding: dict) -> dict:
    b, hr, v, kind = Bundle(), finding["hr"], finding["vendor"], finding["kind"]
    label, wid = finding["system_label"], finding["worker_id"]
    H = b.add(f"HR-{wid}", "Workday HR", f"{hr['name']} in HR", status=hr["status"], hire_date=hr["hire_date"], termination_date=hr["termination_date"],
              annual_salary=fmt(hr["annual_salary"]), pay_group=hr["pay_group"]) if hr else None
    V = b.add(f"{finding['system'].upper()}-{v['raw_id']}", label, f"{v['name']} at the {label.lower()}", raw_id=v["raw_id"], source_value=v["source"],
              annual_salary=fmt(v["salary"]), hire_date=v["hire_date"], active=v["active"], code=v["code"], difference=fmt(finding["delta"])) if v else None
    out: list[Statement] = []
    fact = lambda t, *c: out.append(Statement("fact", t, c))  # noqa: E731
    infer = lambda t, *c: out.append(Statement("inference", t, c))  # noqa: E731
    unresolved = lambda t, *c: out.append(Statement("unresolved", t, c))  # noqa: E731

    if kind == "salary_mismatch":
        fact(f"HR has {fmt(hr['annual_salary'])} a year. The {label.lower()} has {fmt(v['salary'])}, a difference of {fmt(abs(finding['delta']))}.", H, V)
        change = None
        for e in _events(ctx, wid, "comp_change"):
            if cents(e["detail"]["old_annual"]) == v["salary"]:
                change = e
        if change:
            E = b.add(change["event_id"], "HR event history", "Compensation change", effective_date=change["effective_date"],
                      old=fmt(cents(change["detail"]["old_annual"])), new=fmt(cents(change["detail"]["new_annual"])), reason=change["detail"]["reason"])
            infer(f"The vendor still has the salary from before the change on {change['effective_date']}. That update probably never reached them.", V, E)
        elif sorted(str(v["salary"])) == sorted(str(hr["annual_salary"])):
            infer("Both salaries use the same digits in a different order, which suggests a typing error.", H, V)
        else:
            unresolved("No salary change on record accounts for the vendor's value.", H, V)
    elif kind == "missing_record":
        fact(f"{hr['name']} was hired on {hr['hire_date']} and is active in HR, but the vendor's file has no record of them.", H)
        unresolved("The file doesn't say whether the record was never sent or was rejected.", H)
    elif kind == "orphan_record":
        fact(f"The vendor has an active record for ID {v['raw_id']} at {fmt(v['salary'])} a year. HR has no worker with that ID.", V)
        unresolved("Nothing in HR shows who this is. Check for a payment going out before changing anything.", V)
    elif kind == "duplicate_record":
        fact(f"The vendor's file lists ID {v['raw_id']} more than once.", V)
        infer(f"If both records are paid, the overpayment would be {fmt(v['salary'])} a year.", V)
    elif kind == "terminated_but_active":
        fact(f"HR shows {hr['name']} left on {hr['termination_date']}. The vendor still has them as active.", H, V)
        infer("The termination probably never reached the vendor.", H, V)
    elif kind == "unmapped_code":
        fact(f"The vendor uses pay group code {v['code']}, which has no entry in the mapping table.", V)
        infer(f"HR has this worker in {hr['pay_group']}, so that is the likely match.", H, V)
    elif kind == "hire_date_mismatch":
        fact(f"HR has a hire date of {hr['hire_date']}. The vendor has {v['hire_date']}.", H, V)
        y, m, d = hr["hire_date"].split("-")
        if v["hire_date"] == f"{y}-{d}-{m}":
            infer("Day and month are swapped, which suggests a date format error.", H, V)
    elif kind == "unmatched_id":
        fact(f"The vendor's ID {v['raw_id']} is not a valid worker ID.", V)
        if hr:
            infer(f"Name and hire date ({hr['hire_date']}) both point to worker {wid}. A person should confirm before the ID is changed.", H, V)
    fix = finding["fix"]
    F = b.add(f"FIX-{finding['id']}", "Proposed correction", fix["action"], change_from=fix["from"], change_to=fix["to"])
    out.append(Statement("recommendation", f"{fix['action']}: {fix['from']} → {fix['to']}.", (F,)))
    return ctx.explainer.explain(b, out, [(wid, finding["name"])])


def _events(ctx: Context, worker_id: str, kind: str) -> list[dict]:
    rows = ctx.store.query("SELECT * FROM worker_event WHERE worker_id=? AND type=? ORDER BY effective_date", (worker_id, kind))
    return [{**r, "detail": json.loads(r["detail"])} for r in rows]


def plan_csv(items: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["finding", "system", "worker_id", "action", "from", "to"])
    for i in items:
        cells = [i["id"], i["system"], i["worker_id"], i["fix"]["action"], i["fix"]["from"], i["fix"]["to"]]
        writer.writerow([csv_safe(c) for c in cells])
    return out.getvalue()


def csv_safe(value) -> str:
    """Stop spreadsheets from running a cell as a formula."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"-?\d+(\.\d+)?", text) else text
