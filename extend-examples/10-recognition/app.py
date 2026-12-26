"""Employee recognition: small awards, one approval, and a budget that can't be overspent."""
from simulator.engine import App, Invalid, cols, day, facts, form, nice, notice, panel, status, table

from wdkit.money import fmt

QUARTER, QUARTER_START, GIVER_LIMIT = "2026 Q4", "2026-10-01", 30_000


class Example(App):
    def seed(self):
        budgets = {}
        for org, manager, amount in (("ORG-ENG", "21005", 200000), ("ORG-DATA", "21007", 80000), ("ORG-DES", "21008", 60000), ("ORG-FIN", "21009", 60000), ("ORG-OPS", "21010", 80000), ("ORG-SAL", "21011", 80000), ("ORG-SUP", "21012", 120000), ("ORG-PPL", "21001", 50000)):
            budgets[org] = self.put("Recognition budget", {"team": org, "manager": manager, "quarter": QUARTER, "amount": amount})["id"]
        for giver, to, value, message, amount, on in (
            ("21014", "21035", "Customer first", "Joined a customer call on short notice and fixed the export while we were still talking.", 20000, "2026-10-14"),
            ("21016", "21038", "Craft", "Rewrote the slowest query in the nightly job and showed the team how.", 25000, "2026-10-29"),
            ("21006", "21029", "Teamwork", "Covered my support week when I was ill.", 10000, "2026-11-05"),
            ("21018", "21043", "Ownership", "Stayed with an outage until every customer was back.", 25000, "2026-11-18"),
            ("21013", "21006", "Teamwork", "Helped me get the release out on time.", 10000, "2026-12-02"),
            ("21023", "21014", "Teamwork", "Shared a whole quarter of notes with a new colleague.", 25000, "2026-10-20"),
            ("21024", "21025", "Customer first", "Took the hardest call of the week, and the customer thanked us for it.", 15000, "2026-11-24"),
            ("21020", "21023", "Ownership", "Found and fixed a pricing error before it reached a customer.", 25000, "2026-11-12"),
            ("21017", "21024", "Craft", "Built the clearest forecast we've had.", 25000, "2026-11-30"),
            ("21021", "21026", "Teamwork", "Ran the partner event almost alone.", 25000, "2026-12-08")):
            org = self.sim.workers[to]["department_id"]
            a = self.put("Award", {"giver": giver, "recipient": to, "value": value, "message": message, "amount": amount, "budget": budgets[org], "given_on": on, "status": None})
            e = self.start(giver, "Award Event", a, on)
            self.complete(self.open_step(e)["owner"], e["id"])
            self.put("Recognition post", {"posted_on": on}, self.rows("Recognition post")[-1]["id"])
        a = self.put("Award", {"giver": "21035", "recipient": "21031", "value": "Craft", "message": "Found a rare bug that three of us had missed.", "amount": 15000, "budget": budgets["ORG-ENG"], "given_on": "2026-12-18", "status": None})
        self.start("21035", "Award Event", a, "2026-12-18")

    def balance(self, budget):
        rows = self.rows("Award", budget=budget["id"])
        spent, held = (sum(a["amount"] for a in rows if a["status"] == s) for s in ("Approved", "With manager"))
        return {"spent": spent, "held": held, "left": budget["amount"] - spent - held}

    def given(self, who):
        return sum(a["amount"] for a in self.rows("Award", giver=who) if a["given_on"] >= QUARTER_START and a["status"] != "Declined")

    def _meter(self, b):
        x, team = self.balance(b), next(w["department"] for w in self.sim.workers.values() if w["department_id"] == b["team"])
        return {"b": "meter", "label": team, "tone": "bad" if x["left"] <= 5000 else "", "text": f"{fmt(x['spent'])} spent, {fmt(x['held'])} held, {fmt(x['left'])} left of {fmt(b['amount'])}",
                "parts": [{"pct": 100 * x["spent"] / b["amount"]}, {"pct": 100 * x["held"] / b["amount"], "held": True}]}

    def screen_give(self, who, rec):
        F, left = lambda n, **k: self.field("Award", n, **k), GIVER_LIMIT - self.given(who)  # noqa: E731
        people = sorted((w for w in self.sim.workers.values() if w["status"] == "Active" and w["worker_id"] not in (who, self.sim.workers[who]["manager_id"])), key=lambda w: (w["name"], w["worker_id"]))
        mine = [a for a in self.read(who, "Award") if a["giver"] == who]
        return [cols([form("Thank a colleague", "give", [F("recipient", type="select", options=[[w["worker_id"], f"{w['name']}, {w['department']}"] for w in people]), F("value"), F("message", help="Everyone sees this once it's approved."), F("amount", help="From $10 to $250.", value="50")], "Send for approval")],
                     [panel("My limit this quarter", {"b": "meter", "label": "Awards I've given", "text": f"{fmt(GIVER_LIMIT - left)} of {fmt(GIVER_LIMIT)}", "parts": [{"pct": 100 * (GIVER_LIMIT - left) / GIVER_LIMIT}]}),
                      panel("Awards I've given", table(["To", "For", "#Amount", "Status"], [[self.name(a["recipient"]), a["value"], fmt(a["amount"]), status(a["status"])] for a in reversed(mine)], "None yet."))], even=True)]

    def do_give(self, who, v):
        values = self.clean("Award", {k: v.get(k) for k in ("recipient", "value", "message", "amount")}, partial=True)
        to = values["recipient"]
        if to == who:
            raise Invalid("You can't give yourself an award.")
        if to == self.sim.workers[who]["manager_id"]:
            raise Invalid("Awards can't go to your own manager.")
        if self.sim.workers[to]["status"] != "Active":
            raise Invalid("Awards can only go to active workers.")
        if self.given(who) + values["amount"] > GIVER_LIMIT:
            raise Invalid(f"You can give {fmt(GIVER_LIMIT - self.given(who))} more this quarter.")
        budget = self.rows("Recognition budget", team=self.sim.workers[to]["department_id"], quarter=QUARTER)[0]
        left = self.balance(budget)["left"]
        if values["amount"] > left:
            raise Invalid(f"{self.sim.workers[to]['department']} has {fmt(left)} left in its budget this quarter.")
        a = self.write(who, "Award", {**values, "giver": who, "budget": budget["id"], "given_on": day()})
        e = self.start(who, "Award Event", a)
        return f"Sent to {self.name(self.open_step(e)['owner'])}. {fmt(values['amount'])} of the budget is held until they decide."

    def screen_feed(self, who, rec):
        posts = sorted(self.read(who, "Recognition post"), key=lambda p: p["posted_on"], reverse=True)
        return [panel(f"{self.name(p['giver'])} thanked {self.name(p['recipient'])}", {"b": "quote", "text": p["message"]}, facts(("For", p["value"]), ("When", nice(p["posted_on"])))) for p in posts[:6]]

    def screen_approve(self, who, rec):
        out = []
        for e in self.mine(who):
            a = self.get(who, "Award", e["record"])
            back = [x for x in self.rows("Award", giver=a["recipient"], recipient=a["giver"]) if x["status"] != "Declined"]
            out.append(cols([panel(f"{self.name(a['giver'])} wants to thank {self.name(a['recipient'])}", {"b": "quote", "text": a["message"]}, facts(("For", a["value"]), ("Amount", fmt(a["amount"])), ("Sent", nice(a["given_on"])))),
                             notice(f"{self.name(a['recipient'])} also gave {self.name(a['giver'])} an award on {nice(back[-1]['given_on'])}. That may be fine, but it's worth a look.", "warn") if back else None],
                            [panel("Team budget", self._meter(self.row("Recognition budget", a["budget"]))), *self.decision(who, a["id"], "Approve this award?")], even=True))
        return out or [notice("Nothing is waiting for you.")]

    def screen_budgets(self, who, rec):
        rows = self.read(who, "Recognition budget")
        return [panel(f"Budgets, {QUARTER}", *[self._meter(b) for b in rows]) if rows else notice("You don't manage a budget.")]

    def service(self, step, record):
        self.put("Recognition post", {k: record[k] for k in ("giver", "recipient", "value", "message")} | {"posted_on": day()})
        return "Simulated: sent to payroll as a one-time payment and posted for everyone."
