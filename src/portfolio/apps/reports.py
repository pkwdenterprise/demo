"""3. Report Builder: a question becomes a small query plan, and only a valid plan becomes SQL.

Neither the rules parser nor a model ever writes SQL. Both can only fill in this plan.
"""
import csv
import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date

from wdkit.llm import ModelError

from ..context import NOW, Context
from ..dates import AmbiguousDate, find_dates, find_period
from .reconcile import csv_safe

TODAY = NOW.date()
FILTERS = ("department", "location", "title")


class NeedsDetail(Exception):
    """The question can't be answered safely as asked."""


@dataclass(frozen=True)
class Plan:
    measure: str
    dimensions: tuple[str, ...] = ()
    filters: dict[str, list[str]] = field(default_factory=dict)
    as_of: str | None = None
    start: str | None = None
    end: str | None = None


def _phrase(words: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(words)}\b", text) is not None


def parse(ctx: Context, question: str) -> tuple[Plan, str]:
    catalog, low = ctx.config["report_catalog"], question.lower()
    for word in catalog["blocked_words"]:
        if _phrase(word, low):
            raise NeedsDetail(f"Reports can't use '{word}'. It isn't in the field catalog.")
    if re.search(r"\b(not|except|excluding|without|other than)\b", low):
        raise NeedsDetail("Exclusions aren't supported. Name the groups you want to include.")
    if ctx.model:
        try:
            return _model_plan(ctx, question), ctx.model.name
        except (ModelError, NeedsDetail, ValueError, TypeError, KeyError, AttributeError):
            pass  # fall back to the rules parser below
    return _rules_plan(ctx, question), "rules"


def _rules_plan(ctx: Context, question: str) -> Plan:
    catalog, low = ctx.config["report_catalog"], question.lower()
    measure = next((k for k, m in catalog["measures"].items() if any(_phrase(w, low) for w in m["words"])), None)
    if not measure:
        raise NeedsDetail("What should the report measure? You can ask for headcount, turnover, terminations, new hires or average salary.")
    grouping = re.search(r"\b(?:by|per|across|broken down by|grouped by)\b(.*)", low)
    tail = grouping.group(1) if grouping else ""
    dims = tuple(k for k, d in catalog["dimensions"].items() if any(_phrase(w, tail) for w in d["words"]))
    if grouping and not dims:
        raise NeedsDetail("I can group by department, location, tenure or job title.")
    filters = {}
    for f in FILTERS:
        values = [r[f] for r in ctx.store.query(f"SELECT DISTINCT {f} FROM worker ORDER BY 1")]
        hits = [v for v in values if _phrase(v.lower(), low)]
        # "Senior Software Engineer" shouldn't also select "Software Engineer".
        hits = [v for v in hits if not any(v != o and v in o for o in hits)]
        if hits:
            filters[f] = hits
    try:
        if catalog["measures"][measure]["needs"] == "as_of":
            days = find_dates(question, TODAY)
            if len(days) != 1:
                raise NeedsDetail("As of which date? For example: as of 2026-12-01, or as of today.")
            return Plan(measure, dims, filters, as_of=days[0].isoformat())
        period = find_period(question, TODAY)
        if not period:
            raise NeedsDetail("Over which period? For example: in 2026, or from 2026-01-01 to 2026-06-30.")
        return Plan(measure, dims, filters, start=period[0].isoformat(), end=period[1].isoformat())
    except AmbiguousDate as exc:
        raise NeedsDetail(str(exc)) from exc


def _model_plan(ctx: Context, question: str) -> Plan:
    catalog = ctx.config["report_catalog"]
    values = {f: [r[f] for r in ctx.store.query(f"SELECT DISTINCT {f} FROM worker")] for f in FILTERS}
    reply = ctx.model.json(
        "Turn the question into a report plan. Return only JSON with keys measure, dimensions (list), filters (object of lists), "
        "as_of, start, end (YYYY-MM-DD or null). If the date or meaning is unclear, return {\"measure\": null}. "
        f"Today is {TODAY}. Measures: {[(k, m['needs']) for k, m in catalog['measures'].items()]}. "
        f"Dimensions: {list(catalog['dimensions'])}. Filter values: {json.dumps(values)}.",
        question,
    )
    plan = Plan(reply["measure"], tuple(reply.get("dimensions") or ()), reply.get("filters") or {}, reply.get("as_of"), reply.get("start"), reply.get("end"))
    check(ctx, plan)
    return plan


def check(ctx: Context, plan: Plan) -> set[str]:
    """Structural rules for any plan, whoever wrote it. Returns the fields it touches."""
    catalog = ctx.config["report_catalog"]
    if plan.measure not in catalog["measures"]:
        raise NeedsDetail("That measure isn't in the catalog.")
    measure = catalog["measures"][plan.measure]
    if any(d not in catalog["dimensions"] for d in plan.dimensions) or len(set(plan.dimensions)) != len(plan.dimensions):
        raise NeedsDetail("That grouping isn't in the catalog.")
    if any(f not in FILTERS for f in plan.filters) or not all(isinstance(v, list) and v and all(isinstance(x, str) for x in v) for v in plan.filters.values()):
        raise NeedsDetail("That filter isn't supported.")
    try:
        if measure["needs"] == "as_of":
            day = date.fromisoformat(plan.as_of or "")
            if day > TODAY:
                raise NeedsDetail("That date is in the future.")
            if plan.measure == "average_salary" and day != TODAY:
                raise NeedsDetail("Past salaries aren't kept in this data. Ask for average salary as of today.")
        else:
            start, end = date.fromisoformat(plan.start or ""), date.fromisoformat(plan.end or "")
            if start > end or end > TODAY:
                raise NeedsDetail("The period must start before it ends, and can't end in the future.")
    except ValueError as exc:
        raise NeedsDetail("The plan needs valid dates.") from exc
    return {*measure["fields"], *(catalog["dimensions"][d]["field"] for d in plan.dimensions), *plan.filters}


def authorize(ctx: Context, who, plan: Plan) -> None:
    blocked = sorted(check(ctx, plan) - ctx.policy.fields(who))
    if blocked:
        raise PermissionError(f"{who.name} isn't allowed to use: {', '.join(b.replace('_', ' ') for b in blocked)}.")


def _tenure(on: str) -> str:
    years = f"((julianday({on}) - julianday(hire_date)) / 365.25)"
    return f"CASE WHEN {years} < 1 THEN 'Under 1 year' WHEN {years} < 3 THEN '1 to 3 years' WHEN {years} < 5 THEN '3 to 5 years' ELSE '5 years or more' END"


def compile_sql(plan: Plan, scope: set[str]) -> tuple[str, dict]:
    params = {"scope": json.dumps(sorted(scope)), "as_of": plan.as_of, "start": plan.start, "end": plan.end}
    where = ["worker_id IN (SELECT value FROM json_each(:scope))"]
    for f, values in plan.filters.items():
        params[f"f_{f}"] = json.dumps(values)
        where.append(f"{f} IN (SELECT value FROM json_each(:f_{f}))")
    base = " AND ".join(where)

    def part(condition, on, *measures):
        dims = [f"{_tenure(on) if d == 'tenure' else d} AS {d}" for d in plan.dimensions]
        return f"SELECT {', '.join([*dims, *measures])} FROM worker WHERE {base} AND {condition}"

    here = lambda p: f"hire_date <= {p} AND (termination_date IS NULL OR termination_date > {p})"  # noqa: E731
    left = "termination_date BETWEEN :start AND :end"
    keys = ", ".join(plan.dimensions)
    select, group = (f"{keys}, ", f"\nGROUP BY {keys}\nORDER BY {keys}") if keys else ("", "")
    if plan.measure in ("headcount", "average_salary"):
        value = "COUNT(*) AS value, COUNT(*) AS people" if plan.measure == "headcount" else "CAST(ROUND(AVG(annual_salary)) AS INTEGER) AS value, COUNT(*) AS people"
        inner = part(here(":as_of"), ":as_of", "annual_salary")
    elif plan.measure == "turnover":
        value = "ROUND(200.0 * SUM(l) / NULLIF(SUM(o) + SUM(c), 0), 1) AS value, SUM(l) AS people, SUM(o) AS opening, SUM(c) AS closing"
        inner = "\n  UNION ALL ".join([
            part(left, "termination_date", "1 AS l", "0 AS o", "0 AS c"),
            part(here(":start"), ":start", "0 AS l", "1 AS o", "0 AS c"),
            part(here(":end"), ":end", "0 AS l", "0 AS o", "1 AS c"),
        ])
    else:
        value = "COUNT(*) AS value, COUNT(*) AS people"
        leaving = plan.measure == "terminations"
        inner = part(left if leaving else "hire_date BETWEEN :start AND :end", "termination_date" if leaving else ":end", "worker_id")
    return f"SELECT {select}{value}\nFROM (\n  {inner}\n){group}", {k: v for k, v in params.items() if v is not None and f":{k}" in inner}


def run(ctx: Context, who, plan: Plan) -> dict:
    authorize(ctx, who, plan)
    catalog, scope = ctx.config["report_catalog"], ctx.scope(who)
    sql, params = compile_sql(plan, scope)
    rows = ctx.store.query(sql, params)
    hidden = 0
    if plan.measure == "average_salary":
        for r in rows:
            if r["people"] < catalog["small_group_minimum"]:
                r["value"], r["hidden"] = None, True
                hidden += 1
    notes = [f"Covers {len(scope)} workers that {who.name} may see."]
    if hidden:
        notes.append(f"{hidden} group{'s have' if hidden > 1 else ' has'} fewer than {catalog['small_group_minimum']} people, so the average is hidden.")
    if {"department", "location", "title"} & {*plan.dimensions, *plan.filters}:
        notes.append("Department, location and title are current values. Earlier moves aren't tracked.")
    if plan.measure == "turnover":
        notes.append("Turnover is people who left, divided by the average of opening and closing headcount.")
    return {
        "plan": asdict(plan), "plan_id": hashlib.sha256(json.dumps(asdict(plan), sort_keys=True).encode()).hexdigest()[:12],
        "label": catalog["measures"][plan.measure]["label"], "sql": sql,
        "params": {k: (f"{len(scope)} worker IDs" if k == "scope" else v) for k, v in params.items()},
        "rows": rows, "notes": notes,
        "lineage": [{"field": f, "from": "Workday SOAP, Get_Workers" if f != "tenure" else "Calculated from hire_date"} for f in sorted(check(ctx, plan))],
    }


def drill(ctx: Context, who, plan: Plan, group: dict) -> list[dict]:
    """The permitted workers behind one row of a report."""
    if set(group) != set(plan.dimensions):
        raise NeedsDetail("Pick one row of the report.")
    result = run(ctx, who, plan)
    row = next((r for r in result["rows"] if all(r[k] == v for k, v in group.items())), None)
    if not row or row.get("hidden"):
        raise PermissionError("This group is too small to open.")
    where, params = ["worker_id IN (SELECT value FROM json_each(:scope))"], {"scope": json.dumps(sorted(ctx.scope(who))), "a": plan.as_of or plan.start, "b": plan.end}
    if plan.as_of:
        where.append("hire_date <= :a AND (termination_date IS NULL OR termination_date > :a)")
        on = ":a"
    elif plan.measure == "hires":
        where.append("hire_date BETWEEN :a AND :b")
        on = ":b"
    else:
        where.append("termination_date BETWEEN :a AND :b")
        on = "termination_date"
    for n, (f, values) in enumerate(plan.filters.items()):
        params[f"f{n}"] = json.dumps(values)
        where.append(f"{f} IN (SELECT value FROM json_each(:f{n}))")
    for n, (d, value) in enumerate(group.items()):
        params[f"g{n}"] = value
        where.append(f"{_tenure(on) if d == 'tenure' else d} = :g{n}")
    sql = f"SELECT worker_id, name, title, department, location, hire_date, termination_date FROM worker WHERE {' AND '.join(where)} ORDER BY name, worker_id"
    return ctx.store.query(sql, {k: v for k, v in params.items() if re.search(rf":{k}\b", sql)})


def to_csv(result: dict) -> str:
    plan, out = result["plan"], io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([*plan["dimensions"], result["label"], "people"])
    for r in result["rows"]:
        value = "hidden" if r.get("hidden") else (r["value"] / 100 if plan["measure"] == "average_salary" else r["value"])
        w.writerow([*(csv_safe(r[d]) for d in plan["dimensions"]), value, r["people"]])
    w.writerow([])
    w.writerow(["plan", json.dumps(plan)])
    w.writerow(["fields", "; ".join(f"{x['field']} ({x['from']})" for x in result["lineage"])])
    return out.getvalue()
