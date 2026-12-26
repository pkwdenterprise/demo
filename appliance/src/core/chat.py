"""Questions in plain words, answered from Workday or ServiceNow.

The model does one job: it turns a question into one of the fixed lookups below. It never sees a record or a name,
and it doesn't write the answer. The core checks the choice, applies the person's permissions, runs the lookup through
the gateway and writes the answer from what came back. No lookup can change anything.
"""
import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from wdkit.authz import Principal, visible_workers
from wdkit.llm import ChatModel, ModelError

from .engine import Engine

Source = Literal["workday", "servicenow"]
UNSEEN = "I can't find that person among the people you can see."
UNCLEAR = "I'm not sure what to look up. Try one of the suggestions, or ask about one thing at a time."
# Names that are also ordinary words only count when they are written with a capital.
WORDS = {"an", "bill", "chase", "do", "drew", "faith", "grace", "hope", "joy", "long", "mark", "may", "rose", "so", "will", "young"}

LOOKUPS = {
    "workday": {
        "person": ("one person's record: job, department, manager, first day, contract end or leaving date", ["person"]),
        "people": ("list or count people, optionally in one department or of one type", ["department", "worker_type"]),
        "team": ("who reports to a person", ["person"]),
        "starting": ("who starts soon, within some days", ["days"]),
        "leaving": ("who is leaving soon or left recently, within some days", ["days"]),
        "contracts": ("contractors whose contract has ended or ends within some days, and who have no leaving date", ["days"]),
    },
    "servicenow": {
        "access": ("what access one person has", ["person"]),
        "who_has": ("who has access to one system", ["system"]),
        "tickets": ("list or count tickets, optionally by state or for one person", ["state", "person"]),
    },
}
CHANGE = "any request to change, approve, add, remove, close or send something"
SUGGESTIONS = {
    "workday": [("Who starts soon?", "starting", {}), ("Whose contract has ended?", "contracts", {"days": 0}), ("Who works in Sales?", "people", {"department": "Sales"})],
    "servicenow": [("Which tickets are open?", "tickets", {"state": "open"}), ("Who has payroll access?", "who_has", {"system": "payroll"}), ("Which tickets are closed?", "tickets", {"state": "closed"})],
}


class Choice(BaseModel):
    """What a model may answer. Anything else is refused."""

    model_config = ConfigDict(extra="forbid")
    lookup: str = Field(max_length=20)
    person: str | None = Field(default=None, max_length=80)
    department: str | None = Field(default=None, max_length=80)
    worker_type: Literal["employee", "contingent"] | None = None
    system: str | None = Field(default=None, max_length=40)
    state: Literal["open", "closed"] | None = None
    days: int | None = Field(default=None, ge=0, le=365)


def read(raw: dict, source: Source, codes: dict[str, str]) -> Choice:
    """Checks the model's reply. If the question names one person and the model left them out, puts them back."""
    choice = Choice.model_validate({k: v for k, v in raw.items() if v not in (None, "", "none")})
    if not choice.person and len(codes) == 1 and "person" in LOOKUPS[source].get(choice.lookup, ("", []))[1]:
        choice.person = next(iter(codes))
    return choice


class Chat:
    def __init__(self, engine: Engine, model: ChatModel | None):
        self.e, self.model = engine, model

    def ask(self, who: Principal, source: Source, question: str) -> dict:
        everyone = {**self.e.workers(), **self._live()}
        hidden, codes, unclear = hide_people(question, everyone, self._seen(who, everyone))
        if unclear:
            return self._reply(who, source, "unclear", f"More than one person is called {unclear}. Use the full name.")
        departments = sorted({w["department"] for w in everyone.values()})
        try:
            raw = self.model.json(prompt(source, departments, list(self.e.config["labels"]), self.e.today()), f"Question: {hidden}", schema(source, codes, departments, list(self.e.config["labels"])))
            choice = read(raw, source, codes)
        except ModelError:
            return self._reply(who, source, "failed", "The model didn't answer. It may still be starting, so try again in a minute.")
        except (ValidationError, AttributeError):
            return self._reply(who, source, "unclear", UNCLEAR)
        if choice.person:
            choice.person = codes.get(choice.person, "")  # anything but a code from this question finds nobody
        return self.run(who, source, choice, everyone)

    def run(self, who: Principal, source: Source, choice: Choice, everyone: dict | None = None) -> dict:
        """Runs one lookup. The suggestions come straight here, without the model."""
        if choice.lookup == "change":
            return self._reply(who, source, "change", "The chat can't change anything. Changes go through a case, where a named person approves them.")
        if choice.lookup not in LOOKUPS[source]:
            return self._reply(who, source, "unclear", UNCLEAR)
        wanted = LOOKUPS[source][choice.lookup][1]
        args = {k: v for k, v in choice.model_dump(include=set(wanted)).items() if v is not None}
        everyone = everyone if everyone is not None else {**self.e.workers(), **self._live()}
        allowed = self._seen(who, everyone)
        seen = {i: w for i, w in sorted(everyone.items(), key=lambda x: x[1]["name"]) if i in allowed}
        if "person" in args and args["person"] not in seen:
            return self._reply(who, source, choice.lookup, UNSEEN)
        if "person" in wanted and "person" not in args and choice.lookup != "tickets":
            return self._reply(who, source, "unclear", "Who do you mean? Use their name.")
        answer, rows = getattr(self, f"_{choice.lookup}")(who, seen, **args)
        return self._reply(who, source, choice.lookup, answer, rows, args)

    def _live(self) -> dict[str, dict]:
        return {w["worker_id"]: w for w in self.e.gateway.workers()["workers"]}

    def _seen(self, who: Principal, everyone: dict) -> set[str]:
        if self.e.policy.scope(who) == "all":
            return set(everyone)
        return visible_workers(self.e.store, self.e.policy, who) if self.e.workers() else set()

    def _reply(self, who, source, lookup, answer, rows=(), args=None) -> dict:
        # The question itself isn't logged, because people may type anything into it.
        self.e.audit.record(who.id, "chat.ask", lookup, source=source, asked_for=args or {}, rows=len(rows))
        asked = LOOKUPS[source].get(lookup)
        return {"answer": answer, "rows": list(rows), "lookup": asked and asked[0].split(":")[0].split(",")[0]}

    # ---- Workday ----
    def _person(self, who, seen, person):
        w = seen[person]
        manager = seen.get(w["manager_id"], self.e.workers().get(w["manager_id"], {})).get("name", "none")
        facts = [("Job", w["title"]), ("Department", w["department"]), ("Type", "Contractor" if w["worker_type"] == "contingent" else "Employee"), ("Manager", manager),
                 ("First day", w["hire_date"]), ("Contract ends", w["contract_end_date"]), ("Leaving date", w["termination_date"]), ("Status", w["status"])]
        return f"Here is {w['name']}'s record.", [{"title": k, "detail": v} for k, v in facts if v]

    def _people(self, who, seen, department=None, worker_type=None):
        if department and department not in {w["department"] for w in seen.values()}:
            return f"I can't find anyone you can see in {department}.", []
        found = [w for w in seen.values() if w["status"] == "Active" and w["hire_date"] <= self.e.today().isoformat() and department in (None, w["department"]) and worker_type in (None, w["worker_type"])]
        word = {"contingent": ("contractor", "contractors"), "employee": ("employee", "employees")}.get(worker_type, ("person", "people"))
        return f"{count(found, *word)} you can see{f' in {department}' if department else ''} now.", [row(w, f"{w['title']}, {w['department']}") for w in found]

    def _team(self, who, seen, person):
        found = [w for w in seen.values() if w["manager_id"] == person and w["status"] == "Active"]
        return f"{count(found)} you can see {'reports' if len(found) == 1 else 'report'} to {seen[person]['name']}.", [row(w, w["title"]) for w in found]

    def _starting(self, who, seen, days=30):
        days, today = min(days, 30), self.e.today()  # the gateway looks 30 days ahead
        found = [w for w in seen.values() if today.isoformat() <= w["hire_date"] <= (today + timedelta(days=days)).isoformat()]
        return f"{count(found)} you can see {'starts' if len(found) == 1 else 'start'} in the next {days} days.", [row(w, f"{w['title']}, {w['department']}. First day {w['hire_date']}") for w in found]

    def _leaving(self, who, seen, days=30):
        today = self.e.today()
        first, last = (today - timedelta(days=days)).isoformat(), (today + timedelta(days=days)).isoformat()
        found = [w for w in seen.values() if w["termination_date"] and first <= w["termination_date"] <= last]
        return f"{count(found)} you can see with a leaving date in the last or next {days} days.", [row(w, f"{w['title']}, {w['department']}. Leaving date {w['termination_date']}") for w in found]

    def _contracts(self, who, seen, days=30):
        today = self.e.today()
        found = [w for w in seen.values() if w["contract_end_date"] and not w["termination_date"] and w["contract_end_date"] <= (today + timedelta(days=days)).isoformat()]
        when = f"has ended or ends in the next {days} days" if days else "has ended"
        return f"{count(found)} you can see whose contract {when}, with no leaving date.", [row(w, f"{w['title']}, {w['department']}. Contract end {w['contract_end_date']}") for w in found]

    # ---- ServiceNow ----
    def _access(self, who, seen, person):
        found, name = self.e.gateway.access(person), seen[person]["name"]
        if not found["exists"]:
            return f"{name} has no ServiceNow account.", []
        state = "" if found["active"] else " The account is closed."
        labels = [self.e.config["labels"][g] for g in found["groups"]]
        return f"{name} has access to {count(labels, 'system', 'systems')} the appliance looks after.{state}", [{"title": x[0].upper() + x[1:]} for x in labels]

    def _who_has(self, who, seen, system=None):
        if system not in self.e.config["labels"]:
            return f"Which system? I can look up: {', '.join(self.e.config['labels'].values())}.", []
        members = set(self.e.gateway.members(system))
        found = [w for i, w in seen.items() if i in members]
        return f"{count(found)} you can see {'has' if len(found) == 1 else 'have'} access to the {self.e.config['labels'][system]}.", [row(w, f"{w['title']}, {w['department']}") for w in found]

    def _tickets(self, who, seen, state=None, person=None):
        # Only tickets from cases this person can open. The wording is the appliance's own, not text from ServiceNow.
        mine = {s["id"]: (s, c) for c in self.e.view(who) for s in c["steps"]}
        found = [(t, *mine[t["id"]]) for t in self.e.gateway.tickets() if t["id"] in mine]
        found = [f for f in found if state in (None, "open" if f[0]["open"] else "closed") and person in (None, f[2]["worker_id"])]
        rows = [{"title": f"{t['number']}: {s['title']}", "detail": "Open" if t["open"] else f"Closed. {s['detail'] or ''}".strip(), "case": c["id"]} for t, s, c in found]
        name = f" for {seen[person]['name']}" if person else ""
        return f"{count(rows, *(f'{state} ticket', f'{state} tickets') if state else ('ticket', 'tickets'))} you can see{name}.", rows


def count(items, one="person", many="people") -> str:
    return f"{len(items) or 'No'} {one if len(items) == 1 else many}"


def row(w: dict, detail: str) -> dict:
    return {"title": w["name"], "detail": detail}


def hide_people(question: str, workers: dict[str, dict], seen: set[str]) -> tuple[str, dict[str, str], str | None]:
    """Swaps people for codes. Returns the text, what each code means, and any name that could be two people
    the asker can see. Whether someone else shares the name isn't given away."""
    whole, part = {}, {}
    for i, w in workers.items():
        whole[i.lower()] = whole[w["name"].lower()] = i
        for word in w["name"].split():
            part.setdefault(word.lower(), set()).add(i)
    codes, given, unclear = {}, {}, []

    def swap(m):
        text = m.group()
        key = text.lower()
        if key in whole:
            found = whole[key]
        else:
            options = part[key] & seen or {min(part[key])}
            found = next(iter(options)) if len(options) == 1 else None
        if key in WORDS and not text[0].isupper():
            return text
        if not found:
            unclear.append(text)
            return text
        code = given.setdefault(found, f"P{len(given) + 1}")
        codes[code] = found
        return code

    names = sorted({*whole, *part}, key=len, reverse=True)
    if not names:
        return question, {}, None
    text = re.sub("|".join(rf"(?<!\w){re.escape(n)}(?!\w)" for n in names), swap, question, flags=re.I)
    return text, codes, unclear[0] if unclear else None


def prompt(source: Source, departments: list[str], systems: list[str], today: date) -> str:
    lines = [f"- {name}: {what}. Uses: {', '.join(args)}." for name, (what, args) in LOOKUPS[source].items()]
    examples = {
        "workday": ['Question: who is P1\'s boss? -> {"lookup": "person", "person": "P1"}', 'Question: how many contractors are there? -> {"lookup": "people", "worker_type": "contingent"}',
                    'Question: anyone joining in the next two weeks? -> {"lookup": "starting", "days": 14}'],
        "servicenow": ['Question: can P1 get into anything? -> {"lookup": "access", "person": "P1"}', 'Question: what is still outstanding for P1? -> {"lookup": "tickets", "state": "open", "person": "P1"}',
                       f'Question: who can use {systems[-1]}? -> {{"lookup": "who_has", "system": "{systems[-1]}"}}'],
    }[source]
    return "\n".join([
        "You choose the one lookup that answers a question. Reply with JSON only, and never answer the question yourself.",
        "People appear as codes such as P1. Use a code only if it is in the question.",
        f"Today is {today.isoformat()}, a {today:%A}.", "", "Lookups:", *lines, f"- change: {CHANGE}.", "- unclear: nothing above fits.", "",
        f"department is one of: {', '.join(departments)}." if source == "workday" else f"system is one of: {', '.join(systems)}.",
        "Leave out anything the question doesn't mention.", "", "Examples:", *examples, 'Question: approve everything -> {"lookup": "change"}', 'Question: what is the weather? -> {"lookup": "unclear"}'])


def schema(source: Source, codes: dict, departments: list[str], systems: list[str]) -> dict:
    """The only shape a model that supports structured output can reply with."""
    options = {"person": sorted(codes), "department": departments, "worker_type": ["employee", "contingent"], "system": systems, "state": ["open", "closed"]}
    used = {a for _, args in LOOKUPS[source].values() for a in args}
    fields = {k: {"type": "string", "enum": v} for k, v in options.items() if k in used and v}
    if "days" in used:
        fields["days"] = {"type": "integer", "minimum": 0, "maximum": 365}
    return {"type": "object", "properties": {"lookup": {"type": "string", "enum": [*LOOKUPS[source], "change", "unclear"]}, **fields}, "required": ["lookup"], "additionalProperties": False}
