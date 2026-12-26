"""Return to work and accommodations. Health details stay with one role, and each time they're opened is recorded."""
from simulator.engine import (
    App,
    Invalid,
    cols,
    day,
    facts,
    form,
    item,
    listing,
    nice,
    notice,
    panel,
    status,
    table,
    text,
)

SMALL = 5


class Example(App):
    def seed(self):
        for worker, kind, difficulty, health, plan in (
            ("21036", "Adjustment to my current job", "Typing for more than an hour, and long design reviews at a desk.", "Wrist injury. Recovery is expected to take about ten weeks.", "Voice dictation software, and a break from the keyboard every 45 minutes"),
            ("21020", "Returning to work after leave", "Full days on site during the first few weeks.", "Recovering from surgery. Cleared for part-time work.", None)):
            c = self.put("Support case", {"worker": worker, "kind": kind, "needed_from": "2026-12-14", "difficulty": difficulty, "health_details": health, "provider_note": "provider-note.pdf", "status": None})
            event = self.start(worker, "Support Case Event", c, "2026-12-10")
            if plan:
                self.put("Health details opened", {"case": c["id"], "opened_by": "21083", "opened_on": "2026-12-11", "reason": "Preparing for our first conversation"})
                self.put("Work adjustment", {"case": c["id"], "adjustment": plan, "starts": "2026-12-22", "review_on": "2027-02-01"})
                self.complete("21083", event["id"])

    def _plan(self, who, case_id):
        rows = self.read(who, "Work adjustment", case=case_id)
        return panel("Adjustments", table(["What changes", "From", "Review"], [[r["adjustment"], nice(r["starts"]), nice(r["review_on"])] for r in rows])) if rows else None

    # ---- employee ----
    def screen_mine(self, who, rec):
        mine = [c for c in self.read(who, "Support case") if c["worker"] == who]
        if not mine:
            F = lambda n, **k: self.field("Support case", n, **k)  # noqa: E731
            return [cols([form("Ask for support", "ask", [F("kind"), F("needed_from", value=day(7)), F("difficulty", help="Describe the task, not your health."),
                                                         F("health_details", help="Share only what you want to. Only the case specialist can open this."), F("provider_note", help="Simulated. Enter a file name only.")], "Send to the case specialist")],
                         [panel("Who sees what", table(["", "Can see"], [["Case specialist", "Your request and health details"], ["Your manager", "Only the adjustments, if there are any"], ["HR", "One total count, with no names"]])),
                          notice("You'll see the name of anyone who opens your health details, and why they did.")], even=True)]
        c = mine[-1]
        log = self.read(who, "Health details opened", case=c["id"])
        return [cols([panel("My request", facts(("Status", status(c["status"])), ("Request", c["kind"]), ("From", nice(c["needed_from"])), ("What's difficult", c["difficulty"]), ("Health details", c["health_details"] or "None given"), ("Provider note", c["provider_note"]))),
                      self._plan(who, c["id"]), *self.decision(who, c["id"], "Do you agree to this plan?")],
                     [*self.progress(c["id"]), panel("Who opened my health details", table(["Who", "When", "Why"], [[self.name(x["opened_by"]), nice(x["opened_on"]), x["reason"]] for x in log], "Nobody has opened them."))], even=True)]

    def do_ask(self, who, v):
        if any(c["worker"] == who for c in self.rows("Support case")):
            raise Invalid("You already have a request open. Talk to your case specialist about changing it.")
        c = self.write(who, "Support case", {"worker": who, **{k: v.get(k) for k in ("kind", "needed_from", "difficulty", "health_details", "provider_note")}})
        self.start(who, "Support Case Event", c)
        return "Sent. Only the case specialist can read it."

    # ---- case specialist ----
    def screen_cases(self, who, rec):
        rows = self.read(who, "Support case")
        case_id, _, opened = (rec or "").partition("~")
        c = self.get(who, "Support case", case_id) if case_id else next((c for c in rows if c["status"] == "With case specialist"), rows[0])
        allowed = opened and any(x["opened_by"] == who and x["opened_on"] == day() for x in self.read(who, "Health details opened", case=c["id"]))
        health = panel("Health details", facts(("Details", c["health_details"] or "None given"), ("Provider note", c["provider_note"]))) if allowed else form(
            "Health details are closed", "open_health", [self.field("Health details opened", "reason")], "Open them", {"id": c["id"]}, f"{self.name(c['worker'])} will see that you opened them, and your reason.")
        propose = None
        if any(self.open_step(e)["type"] == "Action" for e in self.mine(who, c["id"])):
            propose = form("Propose an adjustment", "propose", [self.field("Work adjustment", "adjustment", help="The manager will read this. Leave out the reason."), self.field("Work adjustment", "starts", value=day(7)), self.field("Work adjustment", "review_on", value=day(49))], "Send to the manager", {"id": c["id"]})
        return [cols([panel("Cases", listing([item(self.name(x["worker"]), x["kind"], x["status"], status(x["status"])["tone"], ["cases", x["id"]], x["id"] == c["id"]) for x in rows]))],
                     [panel(self.name(c["worker"]), facts(("Request", c["kind"]), ("From", nice(c["needed_from"])), ("What's difficult", c["difficulty"]))), self._plan(who, c["id"]), propose, health, *self.progress(c["id"])])]

    def do_open_health(self, who, v):
        c = self.get(who, "Support case", v.get("id", ""))
        self.write(who, "Health details opened", {"case": c["id"], "opened_by": who, "opened_on": day(), "reason": v.get("reason")})
        return {"message": f"Recorded. {self.name(c['worker'])} can see this.", "go": ["cases", f"{c['id']}~open"]}

    def do_propose(self, who, v):
        c = self.get(who, "Support case", v.get("id", ""))
        event = next(iter(self.mine(who, c["id"])), None)
        if not event:
            raise Invalid("This case isn't waiting for a proposal.")
        a = self.write(who, "Work adjustment", {"case": c["id"], **{k: v.get(k) for k in ("adjustment", "starts", "review_on")}})
        if a["review_on"] <= a["starts"]:
            raise Invalid("The review date has to be after the start date.")
        self.complete(who, event["id"])
        return f"Sent to {self.name(self.sim.workers[c['worker']]['manager_id'])}, who sees only the adjustment."

    def finished(self, event, approved):
        if not approved:  # a "no" goes back to the specialist, never to a dead end
            self.start(event["starter"], "Support Case Event", self.row("Support case", event["record"]))

    # ---- manager ----
    def screen_team(self, who, rec):
        rows, asks = self.read(who, "Work adjustment"), []
        by_case = {}
        for r in rows:
            by_case.setdefault(r["case"], []).append(r)
        for case_id, items in by_case.items():
            worker = self.row("Support case", case_id)["worker"]
            if box := self.decision(who, case_id, "Can your team support this?"):
                asks.append(cols([panel(f"Requested for {self.name(worker)}", table(["What changes", "From", "Review"], [[r["adjustment"], nice(r["starts"]), nice(r["review_on"])] for r in items])), text("You aren't shown the reason. If you have questions, ask the case specialist and not the employee.")], box, even=True))
        agreed = [[self.name(self.row("Support case", r["case"])["worker"]), r["adjustment"], nice(r["starts"]), nice(r["review_on"])] for r in rows if self.row("Support case", r["case"])["status"] == "Active plan"]
        return [*asks, panel("Adjustments in place", table(["Person", "What changes", "From", "Review"], agreed, "None right now."))]

    # ---- totals ----
    def screen_totals(self, who, rec):
        n = len(self.rows("Support case"))
        return [panel("Open support cases", {"b": "stats", "items": [{"label": "All teams", "value": str(n) if n >= SMALL else f"Fewer than {SMALL}", "tone": ""}]},
                      text("A small number can point to a person, so exact counts appear only from five cases up. Names, teams and case types are never shown here."))]
