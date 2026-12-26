"""Stuck request tracker. The Process Detective works out what is late, and this adds a manager's view and reminders."""
from simulator.engine import (
    App,
    Invalid,
    button,
    buttons,
    cols,
    day,
    item,
    listing,
    nice,
    notice,
    panel,
    plural,
    table,
    text,
)

from portfolio.apps import process
from wdkit.authz import Denied

STATUS = {"stalled": ("Late", "bad"), "not_routed": ("No owner", "bad"), "on_track": ("On track", "good"), "record_gap": ("Missing record", "warn"), "complete": ("Finished", "good")}
STEP = {"done": "Done", "open": "In progress", "waiting": "Not started", "not_routed": "Nobody assigned", "missing_event": "No completion record"}


class Example(App):
    def _requests(self, who: str) -> list[dict]:
        """Hires and job changes only, for this person's direct reports or, for an HR partner, everyone."""
        rows = self.store.query("SELECT instance_id, worker_id, process FROM bp_instance WHERE process IN ('Hire', 'Job change') ORDER BY instance_id")
        return [r for r in rows if "HR Partner" in self.sim.groups(who) or self.sim.workers[r["worker_id"]]["manager_id"] == who]

    def _open(self, who: str, request: str) -> tuple[dict, dict]:
        row = next((r for r in self._requests(who) if r["instance_id"] == request), None)
        if not row:
            raise Denied(f"{self.name(who)} can only open requests for their own team.")
        return row, process.investigate(self.ctx, request)

    def _recipient(self, to: str) -> str:
        """The person who has the step. If nobody does, the administrator who can assign it."""
        return next((w["worker_id"] for w in self.sim.workers.values() if w["name"] == to and w["status"] == "Active"), "21004")

    def screen_requests(self, who, rec):
        found = [(r, process.investigate(self.ctx, r["instance_id"])) for r in self._requests(who)]
        if not found:
            return [notice("No open hires or transfers for your team.")]
        if rec:
            self._open(who, rec)
        rec = rec or found[0][0]["instance_id"]
        items = []
        for r, d in found:
            by = {s["id"]: s for s in d["steps"]}
            lead = by[d["blockers"][0]] if d["blockers"] else None
            place = "All steps done" if not lead else f"{lead['name']}: {lead['actor'] or 'nobody assigned'}" + (f", {plural(max(lead['hours'] // 24, 0), 'day')}" if lead.get("hours") else "")
            items.append(item(d["instance"]["subject"], place, *STATUS[d["verdict"]], ["requests", r["instance_id"]], r["instance_id"] == rec))
        return [cols([panel("Open requests", listing(items))], self._detail(who, rec))]

    def _detail(self, who, rec):
        _, d = self._open(who, rec)
        by, depth = {s["id"]: s for s in d["steps"]}, {}
        for s in d["steps"]:
            depth[s["id"]] = 1 + max((depth[x] for x in s["depends_on"]), default=-1)
        levels = [[s for s in by.values() if depth[s["id"]] == n] for n in range(max(depth.values()) + 1)]
        graph = {"b": "graph", "levels": [[{"name": s["name"], "state": "late" if s.get("overdue") and s["status"] == "open" else s["status"],
                                            "text": f"{s['overdue']} hours late" if s.get("overdue") and s["status"] == "open" else STEP[s["status"]], "who": s["actor"] or s["owner_role"]} for s in level] for level in levels]}
        sent = self.read(who, "Request reminder", request=rec)
        out = [panel(d["instance"]["subject"], graph)]
        if p := d["proposal"]:
            to = self._recipient(p["to"])
            today = any(r["step"] == p["step_name"] and r["sent_on"] == day() for r in sent)
            if to == who:
                out.append(notice(f"This one is with you. Finish '{p['step_name']}' in Workday to move it along.", "warn"))
            else:
                out.append(panel("Move it along",
                                 text(f"This sends a reminder to {self.name(to)} about '{p['step_name']}'. It can't approve or skip the step."),
                                 notice(f"{self.name(to)} was already reminded today. You can send another tomorrow.") if today else buttons(button(f"Remind {self.name(to)}", "remind", True, request=rec))))
        if sent:
            out.append(panel("Reminders sent", table(["Sent", "To", "Step", "By"], [[nice(r["sent_on"]), self.name(r["sent_to"]), r["step"], self.name(r["sent_by"])] for r in sent])))
        return [*out, {"b": "answer", "title": "What's happening", "answer": d["answer"]}]

    def do_remind(self, who, v):
        row, d = self._open(who, v.get("request", ""))
        if not (p := d["proposal"]):
            raise Invalid("Nothing is late on this request, so there is nobody to remind.")
        if any(r["step"] == p["step_name"] and r["sent_on"] == day() for r in self.rows("Request reminder", request=row["instance_id"])):
            raise Invalid("A reminder about this step was already sent today.")
        to = self._recipient(p["to"])
        if to == who:
            raise Invalid("This step is with you.")
        self.write(who, "Request reminder", {"request": row["instance_id"], "subject": d["instance"]["subject"], "step": p["step_name"], "about_worker": row["worker_id"],
                                             "sent_by": who, "sent_to": to, "sent_on": day(), "message": f"'{p['step_name']}' for {d['instance']['subject']} is waiting for you."})
        return f"Simulated reminder sent to {self.name(to)}."

    def screen_inbox(self, who, rec):
        rows = [r for r in self.read(who, "Request reminder") if r["sent_to"] == who]
        return [panel("Reminders for me", table(["Sent", "From", "About", "Message"], [[nice(r["sent_on"]), self.name(r["sent_by"]), r["subject"], r["message"]] for r in rows], "No reminders. When a manager sends one, it appears here."))]
