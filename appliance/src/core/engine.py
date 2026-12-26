"""Notice, plan, approve, prove. Fixed rules make every decision here, and the AI model has no part in it.

Notice   compare today's workers with the last ones stored
Plan     compare the access someone has with what their department needs
Approve  a named person agrees to every change of access
Prove    when a ticket closes, look at the access itself
"""
import json
import threading
import uuid
from datetime import date, timedelta

from wdkit.approvals import Approvals, Conflict
from wdkit.audit import Audit
from wdkit.authz import AccessPolicy, Denied, Principal, visible_workers
from wdkit.store import Store

from .gateway_client import Gateway, GatewayError

FINISHED = ("done", "rejected")
SOON = timedelta(days=2)


class Engine:
    def __init__(self, store: Store, gateway: Gateway, config: dict, today=date.today):
        self.store, self.gateway, self.config, self.today = store, gateway, config, today
        self.policy, self.audit = AccessPolicy(config), Audit(store)
        self.approvals = Approvals(store, self.audit, self.policy)
        self.bot = self.policy.principal("appliance")
        self.lock = threading.Lock()
        for kind in ("account", *(f"access.{g}" for g in config["labels"])):
            self.approvals.handlers[kind] = lambda payload: {"message": "Approved"}  # _settle passes it on, so a failed send can be tried again
        store.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        store.execute("""CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, key TEXT UNIQUE, kind TEXT, worker_id TEXT, due TEXT,
                         opened TEXT, status TEXT, facts TEXT, note TEXT)""")
        store.execute("""CREATE TABLE IF NOT EXISTS steps (id TEXT PRIMARY KEY, case_id TEXT, template TEXT, grp TEXT, due TEXT, state TEXT,
                         approval_id TEXT, approved_by TEXT, ticket TEXT, detail TEXT)""")

    # ---- small helpers ----
    def meta(self, key: str, default=None):
        row = self.store.one("SELECT value FROM meta WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default

    def _set(self, key: str, value) -> None:
        self.store.execute("INSERT INTO meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))

    def workers(self) -> dict[str, dict]:
        if not self.store.one("SELECT name FROM sqlite_master WHERE name='worker'"):
            return {}
        return {w["worker_id"]: w for w in self.store.query("SELECT * FROM worker")}

    def case(self, case_id: str) -> dict:
        row = self.store.one("SELECT * FROM cases WHERE id=?", (case_id,))
        if not row:
            raise KeyError(case_id)
        return {**row, "facts": json.loads(row["facts"])}

    def steps(self, case_id: str) -> list[dict]:
        return self.store.query("SELECT * FROM steps WHERE case_id=? ORDER BY rowid", (case_id,))

    # ---- notice ----
    def check(self, who: str = "appliance") -> dict:
        """One full round. Safe to run at any time and as often as you like."""
        with self.lock:
            opened, note = [], None
            try:
                opened = self._notice()
            except GatewayError as exc:
                note = str(exc)
            self._settle()
            problems = [*([note] if note else []), *self._send(), *self._prove()]
            self._finish()
            problems = list(dict.fromkeys(problems))
            self._set("last_check", {"at": self.today().isoformat(), "problems": problems})
            if opened or problems:
                self.audit.record(who, "check", "problem" if problems else "ok", opened=opened, problems=problems)
            return {"opened": opened, "problems": problems}

    def _notice(self) -> list[str]:
        answer = self.gateway.workers()
        new, old, today = {w["worker_id"]: w for w in answer["workers"]}, self.workers(), self.today().isoformat()
        if not new or len(old.keys() - new.keys()) > max(3, len(old) // 5):
            raise GatewayError("Workday returned far fewer workers than last time, so nothing was changed. Check the integration account.")
        plans = []
        for i, w in new.items():
            before = old.get(i)
            if self.store.one("SELECT id FROM cases WHERE worker_id=? AND kind='overdue' AND status!='closed'", (i,)):
                if w["termination_date"]:
                    self._leaving_date_arrived(w)
            elif w["termination_date"]:
                if before and before["termination_date"] != w["termination_date"]:
                    plans.append(("leaver", w, w["termination_date"], before))
            elif w["contract_end_date"] and w["contract_end_date"] < today:
                plans.append(("overdue", w, w["contract_end_date"], before))
            elif not before and (old or w["hire_date"] > today):
                plans.append(("joiner", w, w["hire_date"], None))
            elif before and (before["department_id"], before["title"]) != (w["department_id"], w["title"]):
                plans.append(("mover", w, today, before))
        # Look up access before storing anything. If that fails, the same changes are found again next time.
        ready = [(*p, self._plan(p[0], p[1])) for p in plans if not self.store.one("SELECT id FROM cases WHERE key=?", (_key(*p[:3]),))]
        with self.store.transaction():
            opened = [self._open(*p) for p in ready]
            # Someone missing from the answer is kept as they were. Being left out is not the same as leaving.
            columns = answer["kept"]
            self.store.replace_table("worker", [{c: w.get(c) for c in columns} for w in [*new.values(), *(w for i, w in old.items() if i not in new)]])
            self._set("fields", {"kept": answer["kept"], "dropped": answer["dropped"]})
        return opened

    def _leaving_date_arrived(self, w: dict) -> None:
        case = self.case(self.store.one("SELECT id FROM cases WHERE worker_id=? AND kind='overdue' AND status!='closed'", (w["worker_id"],))["id"])
        if case["facts"].get("left_in_workday"):
            return
        with self.store.transaction():
            facts = {**case["facts"], "left_in_workday": w["termination_date"]}
            self.store.execute("UPDATE cases SET facts=?, note=? WHERE id=?", (json.dumps(facts), "The leaving date is now in Workday.", case["id"]))
            if case["status"] == "asking":  # Workday settles it, so the manager needn't answer
                self._add_steps(case["id"], w, w["termination_date"], CLOSING, self.bot)

    # ---- plan ----
    def needs(self, department_id: str) -> list[str]:
        return [*self.config["everyone"], *self.config["departments"].get(department_id, [])]

    def _plan(self, kind: str, w: dict) -> dict:
        if kind == "joiner":
            return {"facts": {}, "steps": [("prepare_laptop", None), ("assign_training", None), *(("add_to_group", g) for g in self.needs(w["department_id"]))]}
        access = self.gateway.access(w["worker_id"])
        facts = {"access": access["groups"]}
        if kind == "mover":
            has, needs = set(access["groups"]), self.needs(w["department_id"])
            facts |= {"needs": needs}
            return {"facts": facts, "steps": [*(("remove_from_group", g) for g in access["groups"] if g not in needs), *(("add_to_group", g) for g in needs if g not in has)]}
        return {"facts": facts, "steps": CLOSING if kind == "leaver" else []}

    def _open(self, kind: str, w: dict, due: str, before: dict | None, plan: dict) -> str:
        case_id = "CASE-" + uuid.uuid4().hex[:8].upper()
        facts = {**plan["facts"], "before": before and {k: before[k] for k in ("title", "department", "department_id", "manager_id")}}
        self.store.execute("INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?)", (
            case_id, _key(kind, w, due), kind, w["worker_id"], due, self.today().isoformat(), "asking" if kind == "overdue" else "open", json.dumps(facts), None))
        self._add_steps(case_id, w, due, plan["steps"], self.bot)
        return case_id

    def _add_steps(self, case_id: str, w: dict, due: str, steps, asked_by: Principal) -> None:
        if steps:
            self.store.execute("UPDATE cases SET status='open' WHERE id=?", (case_id,))
        for template, group in steps:
            step_id, approval, state, detail = "AP-" + uuid.uuid4().hex[:12].upper(), None, "ready", None
            if template in ("add_to_group", "remove_from_group", "close_account"):
                kind = "account" if template == "close_account" else f"access.{group}"
                title = self.title(template, group, w["name"])
                try:
                    approval, state = self.approvals.propose(asked_by, kind, step_id, title, {"step": step_id}, [w["worker_id"]])["id"], "waiting"
                except Conflict as exc:  # for example, the only approver is the person who is moving
                    state, detail = "stuck", str(exc)
            self.store.execute("INSERT INTO steps VALUES (?,?,?,?,?,?,?,?,?,?)", (step_id, case_id, template, group, due, state, approval, None, None, detail))

    def title(self, template: str, group: str | None, name: str) -> str:
        label = self.config["labels"].get(group, "")
        return {"prepare_laptop": f"Prepare a laptop for {name}", "assign_training": f"Assign starter training to {name}",
                "collect_equipment": f"Collect equipment from {name}", "add_to_group": f"Give {name} access to the {label}",
                "remove_from_group": f"Remove {name}'s access to the {label}", "close_account": f"Close every account for {name}"}[template]

    # ---- approve ----
    def decide(self, who: Principal, approval_id: str, approve: bool) -> None:
        with self.lock:
            self.approvals.decide(who, approval_id, approve)
            self._settle()
            self._send()
            self._finish()

    def answer(self, who: Principal, case_id: str, has_left: bool) -> None:
        """The manager says whether someone whose contract has ended has left."""
        self.policy.require(who, "answer.leaving")
        with self.lock:
            case = self.case(case_id)
            w = self.workers()[case["worker_id"]]
            if w["manager_id"] != who.id:
                raise Denied(f"Only {w['name']}'s manager can answer this.")
            if case["status"] != "asking":
                raise Conflict("This was already answered.")
            with self.store.transaction():
                self.audit.record(who.id, "answer.leaving", "left" if has_left else "still here", case=case_id)
                facts = {**case["facts"], "answered_by": who.id, "has_left": has_left}
                note = "HR still needs to enter the leaving date in Workday." if has_left else "HR needs to enter the new contract end date in Workday."
                self.store.execute("UPDATE cases SET facts=?, note=?, status=? WHERE id=?", (json.dumps(facts), note, "asking" if has_left else "closed", case_id))
                if has_left:
                    self._add_steps(case_id, w, case["due"], CLOSING, who)
            self._settle()
            self._send()

    def _settle(self) -> None:
        for s in self.store.query("SELECT id, approval_id FROM steps WHERE state='waiting'"):
            a = self.approvals.get(s["approval_id"])
            if a["status"] in ("done", "rejected"):
                self.store.execute("UPDATE steps SET state=?, approved_by=? WHERE id=?", ("ready" if a["status"] == "done" else "rejected", a["decided_by"], s["id"]))

    def _send(self) -> list[str]:
        problems, people = [], self.workers()
        for s in self.store.query("SELECT s.*, c.worker_id FROM steps s JOIN cases c ON c.id=s.case_id WHERE s.state='ready'"):
            try:
                ticket = self.gateway.send({
                    "id": s["id"], "template": s["template"], "worker_id": s["worker_id"], "due": s["due"], "group": s["grp"],
                    "contingent": people[s["worker_id"]]["worker_type"] == "contingent", "approved_by": s["approved_by"]})
            except GatewayError as exc:
                problems.append(str(exc))
                self.store.execute("UPDATE steps SET detail=? WHERE id=?", (f"Not sent yet. {exc}", s["id"]))
                continue
            self.store.execute("UPDATE steps SET state='sent', ticket=?, detail='The ticket is open.' WHERE id=?", (ticket["number"], s["id"]))
            self.audit.record("appliance", "ticket.raise", "sent", step=s["id"], ticket=ticket["number"], template=s["template"], group=s["grp"])
        return problems

    # ---- prove ----
    def _prove(self) -> list[str]:
        problems = []
        for s in self.store.query("SELECT s.*, c.worker_id FROM steps s JOIN cases c ON c.id=s.case_id WHERE s.state IN ('sent','not_done')"):
            try:
                ticket = self.gateway.ticket(s["id"])
                if ticket["number"] is None:
                    state, detail = "not_done", "The ticket can't be found in ServiceNow."
                elif ticket["open"]:
                    state, detail = "sent", "The ticket is open."
                elif ticket["skipped"]:
                    state, detail = "not_done", "The ticket was closed as skipped or incomplete."
                else:
                    state, detail = self._look(s)
            except GatewayError as exc:
                problems.append(str(exc))
                continue
            if (state, detail) != (s["state"], s["detail"]):
                self.store.execute("UPDATE steps SET state=?, detail=? WHERE id=?", (state, detail, s["id"]))
                if state != s["state"]:
                    self.audit.record("appliance", "work.check", state, step=s["id"], ticket=s["ticket"], detail=detail)
        return problems

    def _look(self, s: dict) -> tuple[str, str]:
        """The ticket is closed. Is the work done?"""
        if s["template"] not in ("add_to_group", "remove_from_group", "close_account"):
            return "done", "The ticket is closed. There is no second record to check it against."
        access = self.gateway.access(s["worker_id"])
        if s["template"] == "close_account":
            if access["active"] or access["groups"]:
                return "not_done", "The ticket is closed, but the account still works."
            return "done", "Checked: the account is closed and has no access."
        has = s["grp"] in access["groups"] and (access["active"] or s["template"] == "remove_from_group")
        if has == (s["template"] == "add_to_group"):
            return "done", "Checked: the access is there." if has else "Checked: the access is gone."
        return "not_done", "The ticket is closed, but the access is still there." if has else "The ticket is closed, but the access isn't there."

    def _finish(self) -> None:
        for c in self.store.query("SELECT id FROM cases WHERE status='open'"):
            if all(s["state"] in FINISHED for s in self.steps(c["id"])):
                self.store.execute("UPDATE cases SET status='done' WHERE id=?", (c["id"],))

    # ---- what each person sees ----
    def view(self, who: Principal) -> list[dict]:
        self.policy.require(who, "cases.view")
        seen, people = visible_workers(self.store, self.policy, who) if self.workers() else set(), self.workers()
        out = []
        for row in self.store.query("SELECT * FROM cases ORDER BY rowid DESC"):
            case = {**row, "facts": json.loads(row["facts"])}
            w, steps, asked = people[case["worker_id"]], [], False
            for s in self.steps(case["id"]):
                theirs = bool(s["approval_id"]) and self.approvals.may_decide(who, self.approvals.get(s["approval_id"]))
                asked, mine = asked or theirs, theirs and s["state"] == "waiting"
                steps.append({**s, "title": self.title(s["template"], s["grp"], w["name"]), "can_decide": mine, "approver": self._approvers(s)})
            if w["worker_id"] == who.id or not (w["worker_id"] in seen or asked):
                continue
            late = case["status"] in ("open", "asking") and case["due"] <= (self.today() + (SOON if case["kind"] == "joiner" else timedelta(0))).isoformat()
            out.append({**case, "worker": {k: w[k] for k in ("worker_id", "name", "title", "department", "hire_date", "contract_end_date", "termination_date")},
                        "manager": people.get(w["manager_id"], {}).get("name"), "steps": steps, "at_risk": late and case["kind"] != "mover",
                        "can_answer": case["status"] == "asking" and w["manager_id"] == who.id and self.policy.can(who, "answer.leaving")})
        return out

    def _approvers(self, step: dict) -> str | None:
        if step["approved_by"]:
            return self.policy.principal(step["approved_by"]).name
        if step["state"] != "waiting":
            return None
        item = self.approvals.get(step["approval_id"])
        return " or ".join(p.name for p in self.policy.principals.values() if self.approvals.may_decide(p, item))

    def reset(self, who: Principal) -> None:
        """Start the demo again. The audit log stays."""
        self.policy.require(who, "demo.reset")
        with self.lock, self.store.transaction():
            self.approvals.archive()
            for table in ("steps", "cases", "meta"):
                self.store.execute(f"DELETE FROM {table}")
            self.store.execute("DROP TABLE IF EXISTS worker")
            self.audit.record(who.id, "demo.reset", "ok")


CLOSING = [("close_account", None), ("collect_equipment", None)]


def _key(kind: str, w: dict, due: str) -> str:
    return f"{kind}:{w['worker_id']}:{due}:{w['department_id']}:{w['title']}" if kind == "mover" else f"{kind}:{w['worker_id']}:{due}"
