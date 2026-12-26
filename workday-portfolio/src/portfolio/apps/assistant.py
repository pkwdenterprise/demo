"""8. Navigation Assistant: from everyday words to an approved task, its details and a draft to confirm."""
import re
from datetime import date

from wdkit.llm import ModelError
from wdkit.privacy import redact

from ..context import NOW, Context
from ..dates import AmbiguousDate, find_dates
from ..questions import find_workers

TODAY = NOW.date()


def match(tasks: list[dict], text: str) -> list[dict]:
    """Approved tasks that fit, best first. Longer phrases count for more."""
    low = text.lower()
    scored = []
    for t in tasks:
        score = sum(len(w.split()) for w in t["words"] if re.search(rf"\b{re.escape(w)}\b", low))
        if t["name"].lower() in low:
            score += 5
        if score:
            scored.append((score, t))
    scored.sort(key=lambda x: -x[0])
    return [t for s, t in scored if s == scored[0][0]]


def _choose(ctx: Context, text: str) -> tuple[list[dict], str]:
    tasks = ctx.config["tasks"]["tasks"]
    found = match(tasks, text)
    if len(found) == 1 or not ctx.model:
        return found, "rules"
    try:
        reply = ctx.model.json(
            'Pick the task the person wants. Return only JSON {"id": task id or null}. Tasks: ' + str([(t["id"], t["name"]) for t in tasks]), redact(text))
        chosen = [t for t in tasks if t["id"] == reply.get("id")]
        return (chosen or found), ctx.model.name if chosen else "rules"
    except (ModelError, AttributeError):
        return found, "rules"


def _read(ctx: Context, who, field: dict, text: str):
    """The value for one field, or None if the text doesn't contain it."""
    if field["type"] == "choice":
        hits = [o for o in field["options"] if re.search(rf"\b{re.escape(o.split()[0].lower())}", text.lower())]
        return hits[0] if len(hits) == 1 else None
    if field["type"] == "worker":
        scope = ctx.scope(who) - {who.id}
        hits = [w for w in find_workers(ctx, text) if w["worker_id"] in scope]
        return f"{hits[0]['name']} ({hits[0]['worker_id']})" if len(hits) == 1 else None
    return None


def _valid(ctx: Context, who, field: dict, value) -> bool:
    if not isinstance(value, str):
        return False
    if field["type"] == "choice":
        return value in field["options"]
    if field["type"] == "date":
        try:
            return bool(date.fromisoformat(value))
        except ValueError:
            return False
    return _read(ctx, who, field, value) == value


def respond(ctx: Context, who, text: str, task_id: str | None = None, values: dict | None = None) -> dict:
    tasks = {t["id"]: t for t in ctx.config["tasks"]["tasks"]}
    engine = "rules"
    if task_id:
        if task_id not in tasks:
            return {"status": "unknown", "message": "That task isn't in the catalog."}
        task = tasks[task_id]
    else:
        found, engine = _choose(ctx, text)
        if not found:
            return {"status": "unknown", "message": "I don't have an approved task for that. Try naming what you want to do, or contact the HR service desk.", "options": []}
        if len(found) > 1:
            return {"status": "choose", "message": "Which of these do you mean?", "options": [{"id": t["id"], "name": t["name"]} for t in found]}
        task = found[0]
    if who.role not in task["roles"]:
        ctx.audit.record(who.id, "assistant.task", "denied", task=task["id"])
        return {"status": "blocked", "message": f"'{task['name']}' isn't available to you. {task['policy']['text']}", "policy": task["policy"], "engine": engine}

    fields = {f["id"]: f for f in task["fields"]}
    known = {k: v for k, v in (values or {}).items() if k in fields and _valid(ctx, who, fields[k], v)}
    problem = None
    try:
        dates = [d.isoformat() for d in find_dates(text, TODAY, assume_next=True)]
    except AmbiguousDate as exc:
        dates, problem = [], str(exc)
    for f in task["fields"]:
        if f["id"] in known:
            continue
        value = (dates.pop(0) if dates else None) if f["type"] == "date" else _read(ctx, who, f, text)
        if value:
            known[f["id"]] = value
    if "start" in known and "end" in known and known["end"] < known["start"]:
        del known["end"]
        problem = "The last day can't be before the first day."
    missing = [f for f in task["fields"] if f["id"] not in known]
    if any(f["type"] == "worker" for f in missing) and find_workers(ctx, text) and not problem:
        problem = "That person isn't in your team, or the name matches more than one person."
    out = {
        "engine": engine, "task": {k: task[k] for k in ("id", "name", "path", "next")}, "policy": task["policy"], "values": known,
        "link": f"sim://larkfield/{task['id']}", "problem": problem,
    }
    if missing:
        ask = missing[0]
        return {**out, "status": "need", "ask": {**ask, "placeholder": "YYYY-MM-DD" if ask["type"] == "date" else None}}
    return {**out, "status": "ready", "draft": task["draft"].format(**known), "writes": bool(task["fields"])}
