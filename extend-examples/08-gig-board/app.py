"""Internal gig board: post a short project, apply, agree the hours, choose someone."""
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
    plural,
    status,
    table,
)

from wdkit.authz import Denied

CAP = 8


class Example(App):
    def seed(self):
        for title, about, skills, hours, start, end, places, by in (
            ("Refresh the customer survey dashboard", "The survey changed in October and three charts no longer match it. Rebuild them and check the totals.", "SQL, charts", 4, 14, 56, 1, "21007"),
            ("Write answers for the sales team's top questions", "Turn 20 common technical questions into short, accurate answers.", "Writing, product knowledge", 3, 7, 35, 2, "21011"),
            ("Try out the new onboarding checklist", "Follow the checklist as if you were new, and note anything that's unclear.", "Attention to detail", 2, 10, 24, 2, "21010")):
            self.put("Gig", {"title": title, "description": about, "skills": skills, "hours": hours, "starts": day(start), "ends": day(end), "places": places, "posted_by": by, "status": "Open"})
        a = self.put("Gig application", {"gig": "GIG-101", "worker": "21030", "gig_owner": "21007", "why": "I test dashboards every week and want to learn how they're built.", "status": None})
        event = self.start("21030", "Gig Application Event", a, "2026-12-16")
        self.complete("21005", event["id"], "Fine for a quiet January.")

    def hours(self, worker):
        """Hours a week this person has been given or has asked for."""
        return sum(self.row("Gig", a["gig"])["hours"] for a in self.rows("Gig application", worker=worker) if a["status"] != "Not selected")

    def left(self, gig):
        return int(gig["places"]) - len(self.rows("Gig application", gig=gig["id"], status="Accepted"))

    def _about(self, g):
        return panel(g["title"], facts(("About", g["description"]), ("Helpful skills", g["skills"]), ("Time", f"{plural(g['hours'], 'hour')} a week, {nice(g['starts'])} to {nice(g['ends'])}"), ("Posted by", f"{self.name(g['posted_by'])}, {self.sim.workers[g['posted_by']]['department']}"), ("Places left", str(self.left(g)))))

    def screen_board(self, who, rec):
        rows = self.read(who, "Gig")
        g = self.get(who, "Gig", rec) if rec else rows[0]
        mine = {a["gig"]: a for a in self.read(who, "Gig application") if a["worker"] == who}
        used = self.hours(who)
        if g["posted_by"] == who:
            box = notice("You posted this one.")
        elif g["id"] in mine:
            box = notice(f"You applied. It's {mine[g['id']]['status'].lower()}. See 'My applications'.")
        elif g["status"] != "Open":
            box = notice("This gig is filled.")
        else:
            box = form("Apply", "apply", [self.field("Gig application", "why")], "Send application", {"gig": g["id"]}, f"You have {plural(CAP - used, 'hour')} a week left for gigs, out of {CAP}. Your manager agrees to the hours first.")
        return [cols([panel("Gigs", listing([item(x["title"], f"{plural(x['hours'], 'hour')} a week, {self.name(x['posted_by'])}", x["status"], status(x["status"])["tone"], ["board", x["id"]], x["id"] == g["id"]) for x in rows]))], [self._about(g), box])]

    def do_apply(self, who, v):
        g = self.get(who, "Gig", v.get("gig", ""))
        if g["posted_by"] == who:
            raise Invalid("You can't apply to a gig you posted.")
        if g["status"] != "Open":
            raise Invalid("This gig is filled.")
        if self.rows("Gig application", gig=g["id"], worker=who):
            raise Invalid("You already applied to this gig.")
        if self.hours(who) + g["hours"] > CAP:
            raise Invalid(f"That would take you over {CAP} hours of gigs a week.")
        a = self.write(who, "Gig application", {"gig": g["id"], "worker": who, "gig_owner": g["posted_by"], "why": v.get("why")})
        self.start(who, "Gig Application Event", a)
        return {"message": "Sent to your manager first.", "go": ["mine", a["id"]]}

    def screen_mine(self, who, rec):
        rows = [a for a in self.read(who, "Gig application") if a["worker"] == who]
        if not rows:
            return [notice("You haven't applied to anything yet.")]
        return [cols([panel(self.row("Gig", a["gig"])["title"], facts(("Status", status(a["status"])), ("Hours a week", str(self.row("Gig", a["gig"])["hours"])), ("Why you applied", a["why"])))], self.progress(a["id"]), even=True) for a in reversed(rows)]

    def screen_gigs(self, who, rec):
        mine = [g for g in self.read(who, "Gig") if g["posted_by"] == who]
        out = []
        for g in mine:
            apps = [a for a in self.read(who, "Gig application", gig=g["id"])]
            ready = [a for a in apps if a["status"] != "With manager"]
            waiting = len(apps) - len(ready)
            right = [panel("Applicants", table(["Person", "Role", "Why", "Status"], [[self.name(a["worker"]), self.sim.workers[a["worker"]]["title"], a["why"], status(a["status"])] for a in ready], "Nobody is ready to choose yet."),
                           notice(f"{plural(waiting, 'more application is', 'more applications are')} waiting for the applicant's manager.") if waiting else None)]
            for a in ready:
                right += self.decision(who, a["id"], f"Choose {self.name(a['worker'])}?")
            out.append(cols([self._about(g)], right, even=True))
        F = lambda n, **k: self.field("Gig", n, **k)  # noqa: E731
        return [*out, form("Post a gig", "post", [F("title"), F("description"), F("skills"), F("hours", value=3), F("starts", value=day(14)), F("ends", value=day(42)), F("places", value=1)], "Post it")]

    def do_post(self, who, v):
        g = self.write(who, "Gig", {**{k: v.get(k) for k in ("title", "description", "skills", "hours", "starts", "ends", "places")}, "posted_by": who})
        if g["starts"] < day() or g["ends"] <= g["starts"]:
            raise Invalid("The gig has to start today or later, and end after it starts.")
        return "Posted to the board."

    def do_decide(self, who, v):
        event = self.row("_event", v.get("event", ""))
        a = self.row("Gig application", event["record"])
        step = self.open_step(event)
        if step and step["id"] == "c" and v.get("decision") == "approve" and self.left(self.row("Gig", a["gig"])) < 1:
            raise Invalid("Every place on this gig is taken.")
        return super().do_decide(who, v)

    def finished(self, event, approved):
        g = self.row("Gig", self.row("Gig application", event["record"])["gig"])
        if approved and self.left(g) < 1:
            self.put("Gig", {"status": "Filled"}, g["id"])

    def screen_team(self, who, rec):
        rows = [a for a in self.read(who, "Gig application") if self.sim.workers[a["worker"]]["manager_id"] == who]
        out = []
        for a in rows:
            g = self.row("Gig", a["gig"])
            if box := self.decision(who, a["id"], f"Agree to {plural(g['hours'], 'hour')} a week?"):
                if self.open_step(self.events(a["id"])[-1])["id"] != "b":
                    raise Denied("This step belongs to the gig owner.")
                out.append(cols([panel(f"{self.name(a['worker'])}: {g['title']}", facts(("Time", f"{plural(g['hours'], 'hour')} a week, {nice(g['starts'])} to {nice(g['ends'])}"), ("Total with this one", f"{self.hours(a['worker'])} of {CAP} hours a week"), ("Why they applied", a["why"])))], box, even=True))
        return [*out, panel("My team's gigs", table(["Person", "Gig", "#Hours a week", "Until", "Status"], [[self.name(a["worker"]), self.row("Gig", a["gig"])["title"], str(self.row("Gig", a["gig"])["hours"]), nice(self.row("Gig", a["gig"])["ends"]), status(a["status"])] for a in rows], "Nobody on your team has applied."))]
