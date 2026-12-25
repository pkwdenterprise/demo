"""6. Regression Testing: what breaks when a contract or an approval route changes?

Expected behavior is taken from the baseline. Each test runs against both versions, and a regression
is a test the baseline passes and the candidate fails.
"""
import copy
import json

from lxml import etree

from wdkit import xmlsafe
from wdkit.contracts import describe, diff
from wdkit.explain import Bundle, Statement
from wdkit.llm import ModelError
from wdkit.paths import CONTRACTS

from ..context import Context
from .process import evaluate

FILES = {"baseline": CONTRACTS / "simulated" / "worker_export_v1.xsd", "candidate": CONTRACTS / "simulated" / "worker_export_v2.xsd"}
PROCESS, BASE, CAND = "Hire", 3, 4
NS = "urn:larkfield:worker-export"
SAMPLE = {"EmployeeID": "21015", "HireDate": "2022-02-14", "CostCenter": "CC-4150", "PayGroup": "BW1", "WorkerType": "Regular", "AnnualSalary": "62400.00"}


def _message(changes: dict) -> etree._Element:
    root = etree.Element(f"{{{NS}}}WorkerExport", run="test", nsmap={None: NS})
    worker = etree.SubElement(root, f"{{{NS}}}Worker")
    for name, value in {**SAMPLE, **changes}.items():
        if value is not None:
            etree.SubElement(worker, f"{{{NS}}}{name}").text = value
    return root


def _contract_tests(base: dict) -> list[dict]:
    tests = [{"name": "Accepts a complete record", "set": {}, "accept": True, "covers": ["WorkerType/" + k for k in SAMPLE]}]
    for path, e in base["elements"].items():
        owner, name = path.rsplit("/", 1)
        if owner != "WorkerType":
            continue
        verb = "Rejects" if e["required"] else "Accepts"
        tests.append({"name": f"{verb} a record without {name}", "set": {name: None}, "accept": not e["required"], "covers": [f"{path} required"]})
    for type_name, values in base["enums"].items():
        field = next(p.rsplit("/", 1)[1] for p, e in base["elements"].items() if e["type"] == type_name)
        tests += [{"name": f"Accepts {field} = {v}", "set": {field: v}, "accept": True, "covers": [f"{type_name}={v}"]} for v in values]
    return [{**t, "area": "Contract", "author": "rules"} for t in tests]


def _model_tests(ctx: Context, base: dict) -> list[dict]:
    """A model may suggest extra records to try. It can't choose the expected result: the baseline decides that."""
    if not ctx.model:
        return []
    try:
        reply = ctx.model.json(
            'Suggest up to 5 unusual but realistic records for testing this XML contract. Return only JSON {"tests":[{"name": str, "set": {field: value or null}}]}.',
            json.dumps({"contract": base, "valid_example": SAMPLE}),
        )
        out = []
        for t in reply["tests"][:5]:
            changes = {k: None if v is None else str(v)[:100] for k, v in t["set"].items() if k in SAMPLE}
            if changes:
                out.append({"name": str(t["name"])[:100], "set": changes, "accept": None, "covers": [], "area": "Contract", "author": ctx.model.name})
        return out
    except (ModelError, KeyError, TypeError, AttributeError):
        return []


def _definition(ctx: Context, version: int) -> list[dict]:
    return json.loads(ctx.store.one("SELECT steps FROM bp_definition WHERE process=? AND version=?", (PROCESS, version))["steps"])


def run(ctx: Context) -> dict:
    contracts = {k: describe(p) for k, p in FILES.items()}
    schemas = {k: xmlsafe.load_schema(p) for k, p in FILES.items()}
    changes = [{**c.dict(), "id": f"CHG-{n:02d}", "area": "Contract"} for n, c in enumerate(diff(contracts["baseline"], contracts["candidate"]), 1)]

    steps = {"baseline": {s["id"]: s for s in _definition(ctx, BASE)}, "candidate": {s["id"]: s for s in _definition(ctx, CAND)}}
    for i in dict.fromkeys([*steps["baseline"], *steps["candidate"]]):
        a, b = steps["baseline"].get(i), steps["candidate"].get(i)
        rows = []
        if a and b:
            rows += [(k, label, a[k], b[k]) for k, label in (("owner_role", "route changed"), ("depends_on", "order changed"), ("sla_hours", "target changed")) if a[k] != b[k]]
        else:
            rows.append(("", "step removed" if a else "step added", a["name"] if a else "absent", b["name"] if b else "gone"))
        for _, kind, old, new in rows:
            gates = kind == "step added" and any(i in s["depends_on"] for s in steps["candidate"].values())
            changes.append({"id": f"CHG-{len(changes) + 1:02d}", "area": "Workflow", "path": f"{PROCESS}/{(a or b)['name']}", "kind": kind,
                            "breaking": kind != "step added" or gates, "before": str(old), "after": str(new)})

    tests = _contract_tests(contracts["baseline"]) + _model_tests(ctx, contracts["baseline"])
    results = []
    for t in tests:
        accepted = {k: s.validate(_message(copy.copy(t["set"]))) for k, s in schemas.items()}
        accept = accepted["baseline"] if t["accept"] is None else t["accept"]
        results.append({**t, "accept": accept, **{k: "pass" if v == accept else "fail" for k, v in accepted.items()}})
    for i, s in steps["baseline"].items():
        c = steps["candidate"].get(i)
        waits = ", ".join(steps["baseline"][d]["name"] for d in s["depends_on"]) or "nothing"
        for name, key in ((f"'{s['name']}' goes to the {s['owner_role']}", "owner_role"), (f"'{s['name']}' waits for {waits}", "depends_on")):
            results.append({"name": name, "area": "Workflow", "author": "rules", "covers": [], "baseline": "pass", "candidate": "pass" if c and c[key] == s[key] else "fail"})
    for n, r in enumerate(results, 1):
        r["id"] = f"T-{n:02d}"
        r["outcome"] = "regression" if (r["baseline"], r["candidate"]) == ("pass", "fail") else ("invalid" if r["baseline"] == "fail" else "ok")

    base = contracts["baseline"]
    rules = {f"{p} required" for p in base["elements"]} | {p for p in base["elements"]} | {f"{t}={v}" for t, vs in base["enums"].items() for v in vs} | {f"{t} pattern" for t in base["patterns"]}
    covered = {c for t in results for c in t["covers"]} & rules
    inflight = [i["instance_id"] for i in ctx.store.query("SELECT * FROM bp_instance WHERE process=? AND version=? ORDER BY 1", (PROCESS, BASE))
                if evaluate(list(steps["baseline"].values()), json.loads(i["events"]))["verdict"] != "complete"]
    return {
        "versions": {"contract": ["Worker export v1", "Worker export v2"], "workflow": [f"{PROCESS} v{BASE}", f"{PROCESS} v{CAND}"]},
        "changes": changes, "tests": results, "coverage": {"covered": len(covered), "total": len(rules), "missing": sorted(rules - covered)},
        "answer": _impact(ctx, changes, results, inflight),
    }


def _impact(ctx: Context, changes, results, inflight) -> dict:
    b, draft = Bundle(), []
    failed = [r for r in results if r["outcome"] == "regression"]
    S = b.add("SUMMARY", "Test run", "Totals", tests=len(results), regressions=len(failed), breaking=sum(c["breaking"] for c in changes), additive=sum(not c["breaking"] for c in changes))
    draft.append(Statement("fact", f"{len(failed)} of {len(results)} tests pass on the baseline and fail on the candidate.", (S,)))
    active = ctx.store.one("SELECT COUNT(*) AS n FROM worker WHERE status='Active'")["n"]
    for c in changes:
        C = b.add(c["id"], f"{c['area']} comparison", f"{c['path']}: {c['kind']}", before=c["before"], after=c["after"])
        name = c["path"].rsplit("/", 1)[-1]
        if not c["breaking"]:
            continue
        if c["kind"] == "requirement changed":
            draft.append(Statement("fact", f"{name} is now required. Files that leave it out will be rejected.", (C,)))
            W = b.add("HR-ACTIVE", "Workday HR", "Active workers in the nightly export", workers=active)
            draft.append(Statement("inference", f"The nightly payroll export covers {active} active workers, so one missing value could reject the whole file.", (C, W)))
        elif c["kind"] == "value removed":
            draft.append(Statement("fact", f"'{c['before']}' is no longer an accepted {name.replace('WorkerKind', 'worker type')}.", (C,)))
        elif c["kind"] == "route changed":
            draft.append(Statement("fact", f"'{name}' now goes to the {c['after']} instead of the {c['before']}.", (C,)))
            if inflight:
                open_ = b.add("IN-FLIGHT", "Process records", "Open transactions on the current version", instances=inflight, count=len(inflight))
                draft.append(Statement("inference", f"{len(inflight)} open transactions started on the current route ({', '.join(inflight)}). Check what happens to them before release.", (C, open_)))
        else:
            draft.append(Statement("fact", f"{c['path']}: {c['kind']}, from {c['before']} to {c['after']}.", (C,)))
    draft.append(Statement("recommendation", "Fix or accept each regression before release. This run covers simulated versions and doesn't certify a Workday release.", (S,)))
    return ctx.explainer.explain(b, draft)
