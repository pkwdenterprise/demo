"""Certification tracker: expiry dates, reminders, and teams that will fall below the holders they need."""
import calendar
from datetime import date

from simulator.engine import (
    TODAY,
    App,
    Invalid,
    button,
    buttons,
    cols,
    day,
    days_until,
    facts,
    form,
    nice,
    notice,
    panel,
    plural,
    status,
    table,
    tag,
)

SOON, QUIET = 30, 7


def add_months(iso: str, months: int) -> str:
    d = date.fromisoformat(iso)
    y, m = divmod(d.month - 1 + int(months), 12)
    return date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1])).isoformat()


class Example(App):
    def seed(self):
        types = [("Customer data handling", "Privacy Training Council", 12, "ORG-SUP", 15), ("First aid responder", "Regional Safety Institute", 24, "ORG-OPS", 2),
                 ("Payroll compliance", "Payroll Standards Board", 12, "ORG-FIN", 3), ("Secure development", "Software Assurance Guild", 24, "ORG-ENG", 25)]
        # Days until expiry for the first few holders. Everyone else has at least four months left.
        near = {"ORG-SUP": [12, 19, 26, -9], "ORG-OPS": [240, -16], "ORG-FIN": [150, 200, 41, 310], "ORG-ENG": [22, -30]}
        for name, issuer, months, team, need in types:
            t = self.put("Certification type", {"name": name, "issuer": issuer, "valid_months": months, "team": team, "minimum": need})
            members = [w["worker_id"] for w in self.sim.workers.values() if w["department_id"] == team and w["status"] == "Active"]
            if team == "ORG-SUP":
                members.sort(key=lambda w: w != "21015")
            holders = members[:len(near[team])] if team in ("ORG-OPS", "ORG-FIN") else [m for m in members if m not in ("21012", "21005")]
            for i, w in enumerate(holders):
                left = near[team][i] if i < len(near[team]) else 130 + 17 * (i % 9)
                expires = day(left)
                self.put("Worker certification", {"worker": w, "type": t["id"], "number": f"{name[0]}{t['id'][-1]}-{int(w) * 7 % 90000 + 10000}", "issued": add_months(expires, -months), "expires": expires,
                                                  "document": f"certificate-{w}.pdf", "reminded_on": day(-2) if left == 19 else None, "status": "Verified"})

    def _latest(self, rows):
        """The verified certificate that lasts longest, for each person and type."""
        best = {}
        for r in rows:
            k = (r["worker"], r["type"])
            if r["status"] == "Verified" and self.sim.workers[r["worker"]]["status"] == "Active" and (k not in best or r["expires"] > best[k]["expires"]):
                best[k] = r
        return list(best.values())

    def coverage(self, type_id):
        t = self.row("Certification type", type_id)
        held = [r for r in self._latest(self.rows("Worker certification", type=type_id)) if self.sim.workers[r["worker"]]["department_id"] == t["team"]]
        now, soon = (sum(days_until(r["expires"]) >= d for r in held) for d in (0, SOON))
        return {"now": now, "soon": soon, "need": int(t["minimum"]), "state": "Short now" if now < t["minimum"] else "Short within 30 days" if soon < t["minimum"] else "Covered"}

    def _left(self, r):
        n = days_until(r["expires"])
        return tag("Expired " + plural(-n, "day") + " ago", "bad") if n < 0 else tag(plural(n, "day") + " left", "warn" if n <= SOON else "good")

    def _due(self, who):
        """Certificates this person may chase: expired, or expiring within 60 days."""
        team = [r for r in self._latest(self.read(who, "Worker certification")) if r["worker"] != who]
        return sorted((r for r in team if days_until(r["expires"]) <= 60), key=lambda r: r["expires"])

    def _quiet(self, r):
        return bool(r["reminded_on"]) and -days_until(r["reminded_on"]) < QUIET

    def screen_teams(self, who, rec):
        orgs = {w["department_id"]: w["department"] for w in self.sim.workers.values()}
        hr = "HR Partner" in self.sim.groups(who)
        types = [t for t in self.read(who, "Certification type") if hr or t["team"] == self.sim.workers[who]["department_id"]]
        meters = []
        for t in types:
            c = self.coverage(t["id"])
            meters.append({"b": "meter", "label": f"{orgs[t['team']]}: {t['name']}", "tone": "" if c["state"] == "Covered" else "bad", "text": f"{c['now']} valid now, {c['soon']} in 30 days, {c['need']} needed. {c['state']}",
                           "parts": [{"pct": 100 * c["soon"] / max(c["need"], 1)}, {"pct": 100 * max(c["now"] - c["soon"], 0) / max(c["need"], 1), "held": True}]})
        due = self._due(who)
        names = {t["id"]: t["name"] for t in self.rows("Certification type")}
        open_ = [r for r in due if not self._quiet(r)]
        rows = [[self.name(r["worker"]), names[r["type"]], nice(r["expires"]), self._left(r), f"Reminded {nice(r['reminded_on'])}" if self._quiet(r) else button("Remind", "remind", id=r["id"])] for r in due]
        return [panel("Coverage", *meters) if meters else notice("No certificate is required for your team."),
                panel("Expired, or expiring within 60 days", table(["Person", "Certificate", "Expires", "", "Reminder"], rows, "Nothing expires in the next 60 days."),
                      buttons(button(f"Remind all {len(open_)}", "remind_all", True)) if len(open_) > 1 else None)]

    def do_remind(self, who, v):
        r = self.get(who, "Worker certification", v.get("id", ""))
        if r["id"] not in {x["id"] for x in self._due(who)}:
            raise Invalid("This certificate isn't due yet.")
        if self._quiet(r):
            raise Invalid(f"{self.name(r['worker'])} was reminded less than a week ago.")
        self.put("Worker certification", {"reminded_on": day()}, r["id"])
        return f"Simulated reminder sent to {self.name(r['worker'])}."

    def do_remind_all(self, who, v):
        due = [r for r in self._due(who) if not self._quiet(r)]
        for r in due:
            self.put("Worker certification", {"reminded_on": day()}, r["id"])
        return f"Simulated reminders sent to {plural(len(due), 'person', 'people')}."

    def screen_mine(self, who, rec):
        mine = [r for r in self.read(who, "Worker certification") if r["worker"] == who]
        types = self.read(who, "Certification type")
        names = {t["id"]: t["name"] for t in types}
        current = [r for r in self._latest(mine)]
        out = [notice(f"You were reminded on {nice(r['reminded_on'])} to renew {names[r['type']]}.", "warn") for r in current if r["reminded_on"] and days_until(r["expires"]) <= 60]
        rows = [[names[r["type"]], r["number"], nice(r["issued"]), nice(r["expires"]), self._left(r) if r["status"] == "Verified" else status(r["status"])] for r in reversed(mine)]
        latest = next((r for r in reversed(mine) if self.events(r["id"])), None)
        return [*out, panel("My certifications", table(["Certificate", "Number", "Issued", "Expires", "Status"], rows, "Nothing recorded yet.")), cols([
            form("Add or renew a certificate", "renew", [self.field("Worker certification", "type", type="select", options=[[t["id"], t["name"]] for t in types], value=current[0]["type"] if current else None), self.field("Worker certification", "number"),
                                                         self.field("Worker certification", "issued", value=day(-1)), self.field("Worker certification", "document", required=True, label="Document file name", help="Simulated. No file is uploaded.", value="renewal.pdf")], "Send to HR",
                 intro="HR checks the document before it counts. The expiry date is worked out for you.")], self.progress(latest["id"], "Latest renewal") if latest else [], even=True)]

    def do_renew(self, who, v):
        clean = self.clean("Worker certification", {k: v.get(k) for k in ("type", "number", "issued", "document")}, partial=True)
        if not clean["document"]:
            raise Invalid("Add the document, so HR can check it.")
        if clean["issued"] > TODAY.isoformat():
            raise Invalid("The issue date can't be in the future.")
        expires = add_months(clean["issued"], self.row("Certification type", clean["type"])["valid_months"])
        if expires <= day():
            raise Invalid(f"A certificate issued on {nice(clean['issued'])} has already expired.")
        if any(r["status"] == "With HR" for r in self.rows("Worker certification", worker=who, type=clean["type"])):
            raise Invalid("HR is already checking a renewal for this certificate.")
        r = self.write(who, "Worker certification", {**clean, "worker": who, "expires": expires})
        self.start(who, "Certification Renewal Event", r)
        return f"Sent to HR. Once checked, it's valid until {nice(expires)}."

    def screen_verify(self, who, rec):
        names = {t["id"]: t["name"] for t in self.rows("Certification type")}
        rows = self.read(who, "Worker certification", status="With HR")
        if not rows:
            return [notice("Nothing to check. Send a renewal as Remy Halloran to see it here.")]
        return [cols([panel(f"{self.name(r['worker'])}: {names[r['type']]}", facts(("Number", r["number"]), ("Issued", nice(r["issued"])), ("Would expire", nice(r["expires"])), ("Document", r["document"]))), *self.decision(who, r["id"], "Does the document match?")],
                     self.progress(r["id"]), even=True) for r in rows]
