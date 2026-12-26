"""Says what is going on in a case, in plain words. This is the AI model's only job.

The rules write each statement and cite the record behind it. A model, if one is connected, may reword them. It sees
codes in place of names, and any sentence that cites nothing or changes a figure is thrown away.
"""
from wdkit.explain import Bundle, Explainer, Statement


def explain(explainer: Explainer, case: dict, people: list[tuple[str, str]], labels: dict[str, str]) -> dict:
    w, facts, b, out = case["worker"], case["facts"], Bundle(), []
    name = w["name"]
    listed = lambda groups: ", ".join(labels[g] for g in groups) or "none"  # noqa: E731
    record = b.add(f"workday:{w['worker_id']}", "Workday", f"Worker record for {name}", **w)
    if case["kind"] == "joiner":
        out.append(Statement("fact", f"{name} joins {w['department']} as {w['title']} on {w['hire_date']}.", (record,)))
    elif case["kind"] == "mover":
        old = b.add(f"before:{w['worker_id']}", "Stored copy", "The same worker at the last check", **facts["before"])
        access = b.add(f"access:{w['worker_id']}", "ServiceNow groups", "Access when the move was noticed", has=listed(facts["access"]), needs=listed(facts["needs"]))
        out.append(Statement("fact", f"{name} moved from {facts['before']['title']} in {facts['before']['department']} to {w['title']} in {w['department']}.", (old, record)))
        if extra := [g for g in facts["access"] if g not in facts["needs"]]:
            out.append(Statement("inference", f"{name} still has access the new job doesn't need: {listed(extra)}.", (access,)))
        if missing := [g for g in facts["needs"] if g not in facts["access"]]:
            out.append(Statement("inference", f"The new job needs access {name} doesn't have yet: {listed(missing)}.", (access,)))
    else:
        access = b.add(f"access:{w['worker_id']}", "ServiceNow groups", "Access when this was noticed", has=listed(facts["access"]))
        if case["kind"] == "overdue":
            out.append(Statement("fact", f"{name}'s contract ended on {case['due']}.", (b.add(f"case:{case['id']}", "Case", "Contract end date found in Workday", contract_end_date=case["due"]),)))
            if w["termination_date"]:
                out.append(Statement("fact", f"Workday now shows {name} left on {w['termination_date']}.", (record,)))
            else:
                out.append(Statement("unresolved", f"Workday has no leaving date for {name}, so nothing has told IT to close the accounts.", (record,)))
        else:
            out.append(Statement("fact", f"{name} leaves on {w['termination_date']}.", (record,)))
        out.append(Statement("fact", f"Access found: {listed(facts['access'])}.", (access,)))
    for s in case["steps"]:
        if s["state"] in ("not_done", "stuck"):
            step = b.add(f"ticket:{s['id']}", "ServiceNow ticket", s["title"], ticket=s["ticket"], result=s["detail"])
            out.append(Statement("unresolved", f"{s['title']}: {s['detail'][0].lower()}{s['detail'][1:]}", (step,)))
    if waiting := [s for s in case["steps"] if s["state"] == "waiting"]:
        cites = tuple(b.add(f"step:{s['id']}", "Approval", s["title"], waiting_for=s["approver"]) for s in waiting)
        out.append(Statement("recommendation", f"Decide on what is waiting: {'; '.join(s['title'] for s in waiting)}.", cites))
    return explainer.explain(b, out, people)
