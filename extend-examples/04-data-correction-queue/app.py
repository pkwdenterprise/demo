"""Data correction queue. Reconciliation finds and explains the mismatches, and this gets each fix approved."""
from simulator.engine import (
    App,
    Invalid,
    cols,
    facts,
    form,
    item,
    listing,
    notice,
    panel,
    stats,
    status,
    table,
)

from portfolio.apps import reconcile
from wdkit.authz import Denied
from wdkit.money import fmt


class Example(App):
    def seed(self):
        for f in reconcile.reconcile(self.ctx)["findings"]:
            self.put("Data correction", {"finding": f["id"], "worker": f["worker_id"] if f["hr"] else None, "person": f["name"], "system": f["system_label"], "issue": f["label"], "annual_effect": -f["delta"],
                                         "fix": f["fix"]["action"], "change_from": f["fix"]["from"], "change_to": f["fix"]["to"], "note": None, "status": "New"})

    def _fixable(self, r):
        return not r["fix"].startswith("Investigate")

    def screen_queue(self, who, rec):
        rows = [r for r in self.read(who, "Data correction") if r["status"] != "Sent to vendor"]
        if not rows:
            return [notice("The queue is empty. Every mismatch was corrected.", "good")]
        waiting = {e["record"] for e in self.mine(who)}
        r = self.get(who, "Data correction", rec) if rec else next((r for r in rows if r["id"] in waiting), rows[0])
        count = lambda s: str(sum(x["status"] == s for x in rows))  # noqa: E731
        top = stats(("Still to fix", str(len(rows))), ("Waiting for HR", count("With HR")), ("Needs rework", count("Needs rework")), ("Annual pay affected", fmt(sum(abs(x["annual_effect"]) for x in rows))))
        left = [panel("Mismatches", listing([item(x["person"], f"{x['issue']}, {x['system'].lower()}", x["status"], status(x["status"])["tone"], ["queue", x["id"]], x["id"] == r["id"]) for x in rows]))]
        finding = next((f for f in reconcile.reconcile(self.ctx)["findings"] if f["id"] == r["finding"]), None)
        right = [{"b": "answer", "title": f"{r['person']}, {r['system'].lower()}", "answer": reconcile.explain(self.ctx, finding)}] if finding else []
        right.append(panel("Proposed fix", facts(("Change", r["fix"]), ("From", r["change_from"]), ("To", r["change_to"]), ("Effect on annual pay", fmt(r["annual_effect"])), ("Checked", r["note"]), ("Status", status(r["status"])))))
        if "Payroll Specialist" in self.sim.groups(who) and r["status"] in ("New", "Needs rework"):
            if r["worker"] == who:
                right.append(notice("This is your own record, so someone else has to prepare the fix.", "warn"))
            elif self._fixable(r):
                right.append(form("Send this fix to HR", "prepare", [self.field("Data correction", "note", required=True, value=r["note"])], "Send for approval", {"id": r["id"]}))
            else:
                right.append(form("Record what you found", "note", [self.field("Data correction", "note", required=True, value=r["note"])], "Save note", {"id": r["id"]}, "Nobody can tell yet who this record belongs to, so there is no fix to approve."))
        return [top, cols(left, [*right, *self.decision(who, r["id"], "Approve this fix?"), *self.progress(r["id"])])]

    def _editable(self, who, id):
        r = self.get(who, "Data correction", id)
        if r["worker"] == who:
            raise Denied("You can't correct your own record.")
        if r["status"] not in ("New", "Needs rework"):
            raise Invalid("This fix was already sent for approval.")
        return r

    def do_note(self, who, v):
        r = self._editable(who, v.get("id", ""))
        self.write(who, "Data correction", {"note": v.get("note")}, r["id"])
        return "Note saved."

    def do_prepare(self, who, v):
        r = self._editable(who, v.get("id", ""))
        if not self._fixable(r):
            raise Invalid("There is no fix to approve until someone finds out who this record belongs to.")
        if not (v.get("note") or "").strip():
            raise Invalid("Say what you checked, so HR can approve it.")
        r = self.write(who, "Data correction", {"note": v["note"]}, r["id"])
        self.start(who, "Data Correction Event", r)
        return "Sent to HR for approval."

    def service(self, step, record):
        return f"Simulated: added to the next correction file for the {record['system'].lower()}."

    def screen_sent(self, who, rec):
        rows = self.read(who, "Data correction", status="Sent to vendor")
        steps = {r["id"]: self.events(r["id"])[-1]["steps"] for r in rows}
        return [panel("Sent to vendors", table(["Person", "Vendor", "Change", "From", "To", "Prepared by", "Approved by"], [
            [r["person"], r["system"], r["fix"], r["change_from"], r["change_to"], self.name(steps[r["id"]][0]["owner"]), self.name(steps[r["id"]][1]["owner"])] for r in rows], "Nothing has been approved yet."))]
