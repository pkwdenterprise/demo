"""4. Process Detective: where is this HR transaction stuck, and who has the next move?"""
import json
from datetime import datetime

from wdkit.explain import Bundle, Statement

from ..context import NOW, Context


def _load(ctx: Context) -> tuple[dict, list[dict]]:
    definitions = {(d["process"], d["version"]): json.loads(d["steps"]) for d in ctx.store.query("SELECT * FROM bp_definition")}
    return definitions, [{**i, "events": json.loads(i["events"])} for i in ctx.store.query("SELECT * FROM bp_instance ORDER BY instance_id")]


def evaluate(steps: list[dict], events: list[dict], now: datetime = NOW) -> dict:
    """Replay the event log over the workflow graph."""
    state = {s["id"]: {**s, "status": "waiting", "actor": None, "since": None, "evidence": None, "done_at": None} for s in steps}
    for e in sorted(events, key=lambda e: (e["at"], e["event_id"])):
        s = state[e["step"]]
        s["evidence"], s["actor"] = e["event_id"], e["actor"]
        if e["action"] == "assigned":
            s["status"], s["since"], s["done_at"] = "open", e["at"], None
        elif e["action"] == "completed":
            s["status"], s["done_at"] = "done", e["at"]
        elif e["action"] == "sent_back":
            s["status"], s["sent_back"] = "waiting", e["event_id"]

    dependents = {i: [s["id"] for s in steps if i in s["depends_on"]] for i in state}

    def downstream(i):
        out = set()
        for d in dependents[i]:
            out |= {d} | downstream(d)
        return out

    gaps = []
    for i, s in state.items():
        s["blocks"] = sorted(d for d in downstream(i) if state[d]["status"] != "done")
        ready = all(state[d]["status"] == "done" for d in s["depends_on"])
        if s["status"] == "open":
            s["hours"] = round((now - datetime.fromisoformat(s["since"])).total_seconds() / 3600)
            s["overdue"] = max(s["hours"] - s["sla_hours"], 0)
            if any(state[d]["status"] == "done" for d in dependents[i]):
                s["status"] = "missing_event"  # later work finished, so the completion was never logged
        elif s["status"] == "waiting" and ready:
            s["status"] = "not_routed"
        if s["status"] in ("missing_event", "not_routed"):
            gaps.append(i)

    unfinished = [s for s in state.values() if s["status"] != "done"]
    active = [s for s in unfinished if s["status"] in ("open", "not_routed")]
    active.sort(key=lambda s: (s["status"] != "not_routed", -s.get("overdue", 0), -len(s["blocks"])))
    if not unfinished:
        verdict = "complete"
    elif all(s["status"] == "missing_event" for s in unfinished):
        verdict = "record_gap"
    elif any(s["status"] == "not_routed" for s in active):
        verdict = "not_routed"
    elif any(s.get("overdue") for s in active):
        verdict = "stalled"
    else:
        verdict = "on_track"
    return {"verdict": verdict, "steps": list(state.values()), "blockers": [s["id"] for s in active], "gaps": gaps}


def list_instances(ctx: Context) -> list[dict]:
    definitions, instances = _load(ctx)
    return [{**{k: i[k] for k in ("instance_id", "process", "version", "subject")},
             "verdict": evaluate(definitions[i["process"], i["version"]], i["events"])["verdict"]} for i in instances]


def investigate(ctx: Context, instance_id: str) -> dict:
    definitions, instances = _load(ctx)
    inst = next((i for i in instances if i["instance_id"] == instance_id), None)
    if not inst:
        raise KeyError(instance_id)
    result = evaluate(definitions[inst["process"], inst["version"]], inst["events"])
    steps = {s["id"]: s for s in result["steps"]}
    b, draft = Bundle(), []
    P = b.add(instance_id, "Process record", inst["subject"], process=inst["process"], version=inst["version"], checked_at=NOW.isoformat(timespec="minutes"),
              steps=len(steps), finished=sum(s["status"] == "done" for s in steps.values()))

    def cite(s):
        id = s["evidence"] or f"DEF-{inst['process']}-{inst['version']}-{s['id']}"
        return b.add(id, "Event log" if s["evidence"] else "Process definition", s["name"], owner_role=s["owner_role"], owner=s["actor"], assigned_at=s["since"],
                     sla_hours=s["sla_hours"], hours_open=s.get("hours"), hours_overdue=s.get("overdue"), blocks=[steps[x]["name"] for x in s["blocks"]], waits_for=s["depends_on"])

    open_steps = [steps[i] for i in result["blockers"]]
    lead = open_steps[0] if open_steps else None
    if result["verdict"] == "complete":
        draft.append(Statement("fact", "Every step is finished.", (P,)))
    for s in open_steps:
        if s["status"] == "not_routed":
            c = cite(s)
            draft.append(Statement("fact", f"Everything before '{s['name']}' is finished, but no one was assigned this step.", (c, P)))
            draft.append(Statement("inference", f"The routing rule for the {s['owner_role']} role probably found nobody to assign.", (c,)))
        elif s["overdue"]:
            draft.append(Statement("fact", f"'{s['name']}' has been with {s['actor']} for {s['hours']} hours. The target is {s['sla_hours']}, so it is {s['overdue']} hours late.", (cite(s),)))
            if s["blocks"]:
                draft.append(Statement("fact", f"It is holding up: {', '.join(steps[x]['name'] for x in s['blocks'])}.", (cite(s),)))
        else:
            extra = " It runs in parallel and isn't the cause of the delay." if result["verdict"] == "stalled" and s is not lead else ""
            draft.append(Statement("fact", f"'{s['name']}' is with {s['actor']} and still within its {s['sla_hours']}-hour target.{extra}", (cite(s),)))
    for s in steps.values():
        if s["status"] == "missing_event":
            draft.append(Statement("unresolved", f"'{s['name']}' has no completion event, though later steps are finished. The log can't show whether it was done.", (cite(s),)))
        if s.get("sent_back"):
            E = b.add(s["sent_back"], "Event log", f"{s['name']} sent back", actor=s["actor"])
            draft.append(Statement("fact", f"{s['actor']} sent this back at '{s['name']}', so an earlier step was reopened. The log doesn't give a reason.", (E,)))
    proposal = None
    if lead and result["verdict"] in ("stalled", "not_routed"):
        c = cite(lead)
        text = (f"Remind {lead['actor']} to act on '{lead['name']}'." if lead["status"] == "open"
                else f"Ask an administrator to assign '{lead['name']}' to someone with the {lead['owner_role']} role.")
        draft.append(Statement("recommendation", text, (c,)))
        proposal = {"instance_id": instance_id, "step": lead["id"], "step_name": lead["name"], "to": lead["actor"] or lead["owner_role"], "message": text}
    elif result["gaps"] and result["verdict"] == "record_gap":
        s = steps[result["gaps"][0]]
        draft.append(Statement("recommendation", f"Ask {s['actor']} to confirm whether '{s['name']}' was done.", (cite(s),)))
        proposal = {"instance_id": instance_id, "step": s["id"], "step_name": s["name"], "to": s["actor"], "message": f"Confirm whether '{s['name']}' was done."}
    return {"instance": {k: inst[k] for k in ("instance_id", "process", "version", "subject")}, **result, "events": inst["events"],
            "answer": ctx.explainer.explain(b, draft, list(ctx.names().items())), "proposal": proposal}
