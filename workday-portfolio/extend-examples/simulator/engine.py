"""Runs an app from its design: typed records, row and field security, and multi-step approvals."""
import json
import re
from datetime import date, timedelta

from portfolio.context import NOW
from wdkit.authz import Denied
from wdkit.money import cents, fmt

from . import design as designs

TODAY = NOW.date()
SELF, MANAGER = "Employee As Self", "Manager"


class Invalid(Exception):
    """The person can fix this. The message is shown as it is."""


def day(offset: int = 0) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def nice(iso: str | None) -> str:
    return f"{date.fromisoformat(iso):%b} {date.fromisoformat(iso).day}, {iso[:4]}" if iso else "none"


def days_until(iso: str) -> int:
    return (date.fromisoformat(iso) - TODAY).days


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else many or word + 's'}"


class App:
    id = ""

    def __init__(self, sim, folder):
        self.sim, self.ctx, self.store = sim, sim.ctx, sim.ctx.store
        self.design = designs.load(folder)
        failed = [c["rule"] for c in self.design["checks"] if not c["ok"]]
        if failed:
            raise ValueError(f"{folder.name}: {'; '.join(failed)}")
        self.id = folder.name[3:]
        self.objects = {o["name"]: o for o in self.design["objects"]}
        self.processes = {p["name"]: p for p in self.design["processes"]}

    def seed(self) -> None:
        pass

    # ---- people ----
    def name(self, worker_id: str | None) -> str:
        return self.sim.workers[worker_id]["name"] if worker_id in self.sim.workers else "none"

    # ---- records without a permission check, for the app's own rules ----
    def rows(self, obj: str, **match) -> list[dict]:
        rows = [json.loads(r["data"]) for r in self.store.query("SELECT data FROM record WHERE app=? AND object=? ORDER BY rowid", (self.id, obj))]
        return [r for r in rows if all(r.get(k) == v for k, v in match.items())]

    def row(self, obj: str, id: str) -> dict:
        found = self.store.one("SELECT data FROM record WHERE app=? AND object=? AND id=?", (self.id, obj, id))
        if not found:
            raise KeyError(id)
        return json.loads(found["data"])

    def put(self, obj: str, values: dict, id: str | None = None) -> dict:
        row = {**(self.row(obj, id) if id else {}), **values}
        if id is None:
            prefix = self.objects[obj]["prefix"] if obj in self.objects else "EV"
            n = self.store.one("SELECT count(*) AS n FROM record WHERE app=? AND object=?", (self.id, obj))["n"]
            row["id"] = f"{prefix}-{n + 101}"
            self.store.execute("INSERT INTO record VALUES (?,?,?,?)", (self.id, obj, row["id"], json.dumps(row)))
        else:
            self.store.execute("UPDATE record SET data=? WHERE app=? AND object=? AND id=?", (json.dumps(row), self.id, obj, id))
        return row

    # ---- security, taken from the design ----
    def _follow(self, obj: str, row: dict, path: str):
        head, _, rest = path.partition(".")
        value = row.get(head)
        if not rest or not value:
            return value
        target = next(f["target"] for f in self.objects[obj]["fields"] if f["name"] == head)
        return self.row(target, value).get(rest)

    def allows(self, who: str, obj: str, row: dict, access: str = "view", domain: str | None = None) -> bool:
        domain, groups = domain or self.objects[obj]["domain"], self.sim.groups(who)
        for s in self.design["security"]:
            if s["domain"] != domain or s["group"] not in groups or (access == "modify" and s["access"] != "modify"):
                continue
            kind, _, path = s["scope"].partition(":")
            if kind == "all" or (kind == "assigned" and any(x["owner"] == who for e in self.events(row["id"]) for x in e["steps"])):
                return True
            if path:
                person = self._follow(obj, row, path)
                if person and ((kind == "self" and person == who) or (kind == "reports" and self.sim.workers[person]["manager_id"] == who)):
                    return True
        return False

    def _trim(self, who: str, obj: str, row: dict) -> dict:
        hidden = {f["name"] for f in self.objects[obj]["fields"] if "domain" in f and not self.allows(who, obj, row, domain=f["domain"])}
        return {k: v for k, v in row.items() if k not in hidden}

    def read(self, who: str, obj: str, **match) -> list[dict]:
        return [self._trim(who, obj, r) for r in self.rows(obj, **match) if self.allows(who, obj, r)]

    def get(self, who: str, obj: str, id: str) -> dict:
        row = self.row(obj, id)
        if not self.allows(who, obj, row):
            raise Denied(f"{self.name(who)} can't open this {obj.lower()}.")
        return self._trim(who, obj, row)

    def write(self, who: str, obj: str, values: dict, id: str | None = None) -> dict:
        """Validated against the data model, then checked against security before anything is stored."""
        old = self.row(obj, id) if id else {}
        clean = self.clean(obj, values, partial=bool(id))
        row = {"id": "", **old, **clean}
        if not self.allows(who, obj, row, "modify") or (old and not self.allows(who, obj, old, "modify")):
            raise Denied(f"{self.name(who)} can't change this {obj.lower()}.")
        for f in self.objects[obj]["fields"]:
            if "domain" in f and clean.get(f["name"]) is not None and not self.allows(who, obj, row, "modify", f["domain"]):
                raise Denied(f"{self.name(who)} can't change '{f['label']}'.")
        return self.put(obj, clean, id)

    def clean(self, obj: str, values: dict, partial: bool = False) -> dict:
        out, fields = {}, {f["name"]: f for f in self.objects[obj]["fields"]}
        if unknown := set(values) - set(fields):
            raise Invalid(f"Unknown field: {', '.join(sorted(unknown))}.")
        for name, f in fields.items():
            if name not in values:
                if partial:
                    continue
                values = {**values, name: f.get("default")}
            v = values[name]
            if isinstance(v, str):
                v = v.strip()
            if v in (None, "", []):
                if f.get("required"):
                    raise Invalid(f"Fill in '{f['label']}'.")
                out[name] = None
                continue
            out[name] = self._typed(f, v)
        return out

    def _typed(self, f: dict, v):
        label, kind = f["label"], f["type"]
        if kind in ("TEXT", "ATTACHMENT"):
            if not isinstance(v, str) or len(v) > 600:
                raise Invalid(f"'{label}' has to be text of up to 600 characters.")
            if "choices" in f and v not in f["choices"]:
                raise Invalid(f"Choose one of the listed values for '{label}'.")
        elif kind == "DATE":
            try:
                if date.fromisoformat(v).isoformat() != v:
                    raise ValueError
            except (TypeError, ValueError):
                raise Invalid(f"'{label}' has to be a date.") from None
        elif kind == "BOOLEAN":
            if not isinstance(v, bool):
                raise Invalid(f"'{label}' has to be yes or no.")
        elif kind in ("DECIMAL", "CURRENCY"):
            if isinstance(v, str):
                if not re.fullmatch(r"\d{1,9}(\.\d{1,2})?", v):
                    raise Invalid(f"'{label}' has to be a number, such as 25 or 25.50.")
                v = cents(v) if kind == "CURRENCY" else float(v) if "." in v else int(v)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise Invalid(f"'{label}' has to be a number.")
            low, high = f.get("min"), f.get("max")
            if (low is not None and v < low) or (high is not None and v > high):
                show = fmt if kind == "CURRENCY" else str
                raise Invalid(f"'{label}' has to be between {show(low or 0)} and {show(high)}." if high is not None else f"'{label}' has to be at least {show(low)}.")
        elif kind == "SINGLE_INSTANCE":
            self._exists(f, v)
        elif kind == "MULTI_INSTANCE":
            if not isinstance(v, list):
                raise Invalid(f"'{label}' has to be a list.")
            for x in v:
                self._exists(f, x)
        return v

    def _exists(self, f: dict, v) -> None:
        if f["target"] == "WORKER":
            ok = v in self.sim.workers
        elif f["target"] in designs.DELIVERED:
            ok = v in {w["department_id"] for w in self.sim.workers.values()} | {w["location"] for w in self.sim.workers.values()}
        else:
            ok = isinstance(v, str) and any(r["id"] == v for r in self.rows(f["target"]))
        if not ok:
            raise Invalid(f"'{f['label']}' doesn't match a known record.")

    # ---- approvals, taken from the design ----
    def events(self, record_id: str | None = None) -> list[dict]:
        rows = self.rows("_event")
        return [e for e in rows if record_id is None or e["record"] == record_id]

    def start(self, who: str, process: str, record: dict, at: str | None = None) -> dict:
        steps = [{**{k: s.get(k) for k in ("id", "name", "type", "by", "when", "when_text", "status")}, "state": "waiting", "owner": None, "at": None, "note": None, "record_status": s.get("status")}
                 for s in self.processes[process]["steps"]]
        steps[0].update(state="done", owner=who, at=at or day())
        event = self.put("_event", {"process": process, "record": record["id"], "starter": who, "state": "open", "steps": steps})
        self._advance(event)
        return self.row("_event", event["id"])

    def _owner(self, event: dict, by: str, record: dict) -> str:
        kind, _, rest = by.partition(":")
        if by == "starter":
            return event["starter"]
        if kind == "field":
            return record[rest]
        if kind == "manager":
            owner = self.sim.workers[record[rest]]["manager_id"] or record[rest]
        else:
            owner = next(p for p in self.sim.people if rest in self.sim.people[p])
        return owner

    def _advance(self, event: dict) -> None:
        obj = self.processes[event["process"]]["object"]
        for s in event["steps"]:
            if s["state"] in ("done", "skipped"):
                continue
            record = self.row(obj, event["record"])
            if s["when"] and not getattr(self, s["when"])(record):
                s["state"] = "skipped"
                continue
            if s["by"] == "system":
                s.update(state="done", at=day(), note=self.service(s, record))
                self.put("_event", event, event["id"])
                continue
            owner = self._owner(event, s["by"], record)
            if s["type"] == "Approval" and owner == event["starter"] and s["by"] != "starter":
                # Nobody approves their own request, so it moves up one level.
                owner = self.sim.workers[owner]["manager_id"]
                if not owner:
                    raise Invalid("There is nobody else who can approve this.")
            s.update(state="open", owner=owner, at=day())
            if s["record_status"]:
                self.put(obj, {"status": s["record_status"]}, event["record"])
            self.put("_event", event, event["id"])
            return
        event["state"] = "done"
        self.put("_event", event, event["id"])
        if status := self.processes[event["process"]].get("done"):
            self.put(obj, {"status": status}, event["record"])
        self.finished(event, True)

    def service(self, step: dict, record: dict) -> str:
        """What an automatic step does. Returns a line for the history."""
        return "Done automatically."

    def finished(self, event: dict, approved: bool) -> None:
        pass

    def open_step(self, event: dict) -> dict | None:
        return next((s for s in event["steps"] if s["state"] == "open"), None)

    def mine(self, who: str, record_id: str | None = None) -> list[dict]:
        """Open events waiting for this person."""
        return [e for e in self.events(record_id) if (s := self.open_step(e)) and s["owner"] == who]

    def complete(self, who: str, event_id: str, note: str | None = None, approve: bool = True, only: str | None = None) -> dict:
        event = self.row("_event", event_id)
        step = self.open_step(event)
        if not step:
            raise Invalid("This was already decided.")
        if step["owner"] != who:
            raise Denied(f"This step is with {self.name(step['owner'])}, not {self.name(who)}.")
        if only and step["type"] != only:
            raise Denied("This step isn't an approval.")
        if not approve and not (note or "").strip():
            raise Invalid("Say why, so the person knows what to do next.")
        step.update(state="done" if approve else "declined", at=day(), note=(note or "").strip()[:600] or None)
        if not approve:
            event["state"] = "declined"
        self.put("_event", event, event_id)
        if approve:
            self._advance(event)
        else:
            process = self.processes[event["process"]]
            self.put(process["object"], {"status": process.get("declined", "Declined")}, event["record"])
            self.finished(event, False)
        return self.row("_event", event_id)

    def do_decide(self, who: str, v: dict) -> dict:
        event = self.complete(who, v.get("event", ""), v.get("note"), v.get("decision") == "approve", only="Approval")
        nxt = self.open_step(event)
        said = "Approved." if v.get("decision") == "approve" else "Declined, with your reason."
        return {"message": said + (f" It's now with {self.name(nxt['owner'])}." if nxt else "")}

    # ---- page blocks ----
    def field(self, obj: str, name: str, **over) -> dict:
        """A form field built from the data model, so the form and the model can't disagree."""
        f = next(f for f in self.objects[obj]["fields"] if f["name"] == name)
        kind = {"DATE": "date", "DECIMAL": "number", "CURRENCY": "money", "BOOLEAN": "check"}.get(f["type"], "text")
        if "choices" in f:
            kind, over = "select", {"options": [[c, c[0].upper() + c[1:]] for c in f["choices"]], **over}
        elif f.get("long"):
            kind = "long"
        return {"name": name, "label": f["label"], "type": kind, "required": bool(f.get("required")), "min": f.get("min"), "max": f.get("max"), **over}

    def decision(self, who: str, record_id: str, question: str = "Your decision") -> list[dict]:
        return [{"b": "form", "title": question, "action": "decide", "hidden": {"event": e["id"]},
                 "fields": [{"name": "note", "label": "Note (needed if you decline)", "type": "long"}],
                 "buttons": [{"label": "Approve", "values": {"decision": "approve"}, "primary": True}, {"label": "Decline", "values": {"decision": "decline"}}]}
                for e in self.mine(who, record_id) if self.open_step(e)["type"] == "Approval"]

    def progress(self, record_id: str, title: str = "Progress") -> list[dict]:
        out = []
        for e in self.events(record_id)[-1:]:
            out.append({"b": "steps", "title": title, "items": [
                {"name": s["name"], "state": s["state"], "who": self.name(s["owner"]) if s["owner"] else "Automatic" if s["by"] == "system" else designs.by_text(s["by"]),
                 "at": nice(s["at"]) if s["at"] else None, "note": s["note"] or (f"Not needed: {s['when_text'][0].lower()}{s['when_text'][1:]}" if s["state"] == "skipped" else None)}
                for s in e["steps"]]})
        return out

    def screens(self, who: str) -> list[dict]:
        groups = self.sim.groups(who)
        return [s for s in self.design["screens"] if groups & set(s["for"])]

    def page(self, who: str, screen: str | None, rec: str | None) -> dict:
        allowed = self.screens(who)
        if screen and screen not in {s["id"] for s in self.design["screens"]}:
            raise KeyError(screen)
        current = next((s for s in allowed if s["id"] == screen), None)
        if screen and not current:
            raise Denied(f"{self.name(who)} doesn't have access to this screen.")
        if not current:
            if not allowed:
                raise Denied(f"{self.name(who)} doesn't have access to this app.")
            start = next((p.get("start") for p in self.design["people"] if p["id"] == who), None)
            current, rec = next((s for s in allowed if s["id"] == start), allowed[0]), None
        # A record named in the address is checked here, before any screen gets to run.
        prefix, _, _ = (rec or "").partition("-")
        for o in self.design["objects"]:
            if rec and o["prefix"] == prefix:
                self.get(who, o["name"], rec.partition("~")[0])
        return {"screens": [{"id": s["id"], "name": s["name"]} for s in allowed], "screen": current["id"], "rec": rec,
                "blocks": [b for b in getattr(self, f"screen_{current['id']}")(who, rec) if b]}

    def act(self, who: str, action: str, values: dict) -> dict:
        handler = getattr(self, f"do_{action}", None) if re.fullmatch(r"[a-z_]+", action) else None
        if not handler:
            raise KeyError(action)
        try:
            with self.store.transaction():
                result = handler(who, values)
        except Denied:
            self.ctx.audit.record(who, f"{self.id}.{action}", "denied")
            raise
        self.ctx.audit.record(who, f"{self.id}.{action}", "ok")
        return result if isinstance(result, dict) else {"message": result}


# ---- block helpers, shared by every app ----
def status(value):
    """A record's status, colored by whether it still needs someone."""
    done = {"Approved", "Verified", "Accepted", "Active plan", "Closed", "Sent to vendor", "Access granted", "Open", "Published"}
    return tag(value, "good" if value in done else "bad" if value in ("Declined", "Not selected", "Expired") else "" if value in ("Draft", "New", "Filled") else "warn")


def tag(text, tone=""):
    return {"t": text, "tone": tone}


def link(text, screen, rec=None):
    return {"t": text, "go": [screen, rec]}


def button(text, action, primary=False, **values):
    return {"t": text, "act": action, "values": values, "primary": primary}


def panel(title, *blocks):
    return {"b": "panel", "title": title, "blocks": [b for b in blocks if b]}


def cols(left, right, even=False):
    return {"b": "cols", "left": [b for b in left if b], "right": [b for b in right if b], "even": even}


def table(columns, rows, empty="Nothing here yet."):
    """Column names starting with # hold numbers."""
    return {"b": "table", "columns": [{"label": c.lstrip("#"), "num": c.startswith("#")} for c in columns], "rows": rows, "empty": empty}


def facts(*pairs):
    return {"b": "facts", "items": [[k, v] for k, v in pairs if v not in (None, "")]}


def stats(*items):
    return {"b": "stats", "items": [{"label": i[0], "value": i[1], "tone": i[2] if len(i) > 2 else ""} for i in items]}


def notice(text, tone=""):
    return {"b": "notice", "text": text, "tone": tone}


def text(value):
    return {"b": "text", "text": value}


def form(title, action, fields, submit, hidden=None, intro=None):
    return {"b": "form", "title": title, "action": action, "fields": fields, "hidden": hidden or {}, "intro": intro, "buttons": [{"label": submit, "values": {}, "primary": True}]}


def buttons(*items):
    return {"b": "buttons", "items": [i for i in items if i]}


def listing(items, empty="Nothing here yet."):
    return {"b": "list", "items": items, "empty": empty}


def item(title, sub, badge, tone, go, current=False):
    return {"title": title, "sub": sub, "badge": badge, "tone": tone, "go": go, "current": current}
