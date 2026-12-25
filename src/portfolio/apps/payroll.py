"""2. Payroll Detective: why did net pay change between two periods?

It compares components that payroll already produced. It never calculates pay or tax.
"""
import json

from wdkit.explain import Bundle, Statement
from wdkit.money import cents, fmt

from ..context import Context
from ..questions import find_workers


def compare(ctx: Context, worker_id: str) -> dict | None:
    """Component deltas for the two latest periods. Deltas plus `unresolved` always equal the net change."""
    rows = ctx.store.query("SELECT * FROM pay_result WHERE worker_id=? ORDER BY period DESC LIMIT 2", (worker_id,))
    if len(rows) < 2:
        return None
    after, before = rows
    sides = [{x["component"]: x for x in json.loads(r["lines"])} for r in (before, after)]
    components = []
    for name in dict.fromkeys([*sides[0], *sides[1]]):
        old, new = (s.get(name) for s in sides)
        a, b = (cents(x["amount"]) if x else 0 for x in (old, new))
        components.append({
            "component": name, "category": (new or old)["category"], "before": a, "after": b, "delta": b - a,
            "hours_before": old and old["hours"], "hours_after": new and new["hours"],
        })
    net = [cents(r["reported_net"]) for r in (before, after)]
    gaps = [n - sum(c[k] for c in components) for n, k in zip(net, ("before", "after"), strict=True)]
    return {
        "worker_id": worker_id, "before": _period(before), "after": _period(after), "components": components,
        "net_before": net[0], "net_after": net[1], "net_change": net[1] - net[0], "unresolved": gaps[1] - gaps[0],
    }


def _period(r: dict) -> dict:
    return {k: r[k] for k in ("result_id", "period", "start_date", "end_date", "payment_date")}


def _cause(component: dict, events: list[dict]) -> dict | None:
    """The recorded event that accounts for this change, if one does."""
    for e in events:
        d = e["detail"]
        if component["component"] == "Base pay" and e["type"] == "unpaid_leave":
            if (component["hours_before"] or 0) - (component["hours_after"] or 0) == d["hours"]:
                return e
        if component["component"] == "Base pay" and e["type"] == "comp_change":
            return e
        if e["type"] == "benefit_change" and d["component"] == component["component"]:
            if cents(d["new"]) - cents(d["old"]) == -component["delta"]:
                return e
    return None


def _why(event: dict) -> str:
    d, when = event["detail"], event["effective_date"]
    if event["type"] == "unpaid_leave":
        return f"{d['days']} days of unpaid leave from {when} removed {d['hours']} paid hours."
    if event["type"] == "benefit_change":
        return f"The cost went from ${d['old']} to ${d['new']} on {when} ({d['reason'].lower()})."
    return f"Pay changed on {when} ({d['reason'].lower()})."


def investigate(ctx: Context, worker_id: str) -> dict:
    c = compare(ctx, worker_id)
    name = ctx.names()[worker_id]
    if c is None:
        return {"status": "no_data", "message": f"{name} doesn't have two pay periods to compare yet."}
    events = [
        {**e, "detail": json.loads(e["detail"])}
        for e in ctx.store.query(
            "SELECT * FROM worker_event WHERE worker_id=? AND effective_date BETWEEN ? AND ? ORDER BY effective_date",
            (worker_id, c["before"]["start_date"], c["after"]["end_date"]),
        )
    ]
    b, draft = Bundle(), []
    N = b.add(c["after"]["result_id"], "Payroll results", f"Net pay, {c['before']['period']} and {c['after']['period']}",
              net_before=fmt(c["net_before"]), net_after=fmt(c["net_after"]), net_change=fmt(c["net_change"]),
              period_before=c["before"]["period"], period_after=c["after"]["period"])
    if c["net_change"] == 0:
        draft.append(Statement("fact", f"Net pay was {fmt(c['net_after'])} in both periods.", (N,)))
    else:
        verb = "fell" if c["net_change"] < 0 else "rose"
        draft.append(Statement("fact", f"Net pay {verb} by {fmt(abs(c['net_change']))}, from {fmt(c['net_before'])} to {fmt(c['net_after'])}.", (N,)))

    changed = sorted((x for x in c["components"] if x["delta"]), key=lambda x: -abs(x["delta"]))
    open_items = []
    for n, x in enumerate(changed, 1):
        lift = x["delta"] > 0
        X = b.add(f"LINE-{worker_id}-{n}", "Payroll results", x["component"], before=fmt(x["before"]), after=fmt(x["after"]), effect_on_net=fmt(x["delta"]),
                  hours_before=x["hours_before"], hours_after=x["hours_after"])
        effect = f"{x['component']} {'raised' if lift else 'lowered'} net pay by {fmt(abs(x['delta']))}."
        event = _cause(x, events)
        x["cause"] = event["event_id"] if event else None
        if event:
            d = event["detail"]
            E = b.add(event["event_id"], "HR event history", event["type"].replace("_", " "), effective_date=event["effective_date"], **d)
            draft.append(Statement("fact", effect, (X,)))
            draft.append(Statement("inference", f"Likely cause: {_why(event)}", (X, E)))
        elif x["category"] == "tax" or x["component"].startswith("Retirement"):
            x["follows_pay"] = True
        else:
            draft.append(Statement("unresolved", f"{effect} No recorded event explains it.", (X,)))
            open_items.append(X)
    if follows := [x for x in changed if x.get("follows_pay")]:
        total = sum(x["delta"] for x in follows)
        W = b.add(f"WITHHOLDING-{worker_id}", "Payroll results", "Withholding and retirement changes", total=fmt(abs(total)), lines={x["component"]: fmt(x["delta"]) for x in follows})
        draft.append(Statement("unresolved", f"Withholding and retirement changes {'raised' if total > 0 else 'lowered'} net pay by {fmt(abs(total))}, as payroll reported them. This tool has no tax or plan rules, so it can't confirm they are right.", (W,)))
    if c["unresolved"]:
        G = b.add(f"GAP-{worker_id}", "Arithmetic check", "Amount the pay lines don't account for", unresolved=fmt(abs(c["unresolved"])), direction="lower" if c["unresolved"] < 0 else "higher")
        draft.append(Statement("unresolved", f"{fmt(abs(c['unresolved']))} of the change is not on any pay line. Part of the pay record is missing.", (G,)))
        open_items.append(G)
    if open_items:
        draft.append(Statement("recommendation", "Ask payroll operations for the source of the unexplained amount before replying to the employee.", tuple(open_items)))
    answer = ctx.explainer.explain(b, draft, [(worker_id, name)])
    return {"status": "ok", "name": name, "comparison": c, "answer": answer}


def ask(ctx: Context, question: str, scope: set[str]) -> dict:
    matches = [w for w in find_workers(ctx, question) if w["worker_id"] in scope]
    if not matches:
        return {"status": "clarify", "message": "Which employee do you mean? Use a full name or a worker ID.", "options": []}
    if len(matches) > 1:
        return {"status": "clarify", "message": "More than one employee matches. Which one?", "options": matches}
    return {**investigate(ctx, matches[0]["worker_id"]), "worker": matches[0]}
