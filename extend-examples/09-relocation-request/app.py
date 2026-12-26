"""Relocation request: collect a few details, itemize the cost, and route approvals by amount."""
from simulator.engine import (
    App,
    Invalid,
    button,
    buttons,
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
)

from wdkit.money import fmt

LIMIT = 1_000_000  # cents
MILES = {("Austin", "Chicago"): 1120, ("Austin", "Denver"): 920, ("Austin", "Portland"): 2040, ("Chicago", "Denver"): 1000, ("Chicago", "Portland"): 2120, ("Denver", "Portland"): 1250}
RATES = [("movers_base", "Movers, base price", 180000, "Per move"), ("movers_mile", "Movers, distance", 110, "Per mile, plus a quarter more for each extra person"), ("travel", "Travel", 42000, "Per person"),
         ("housing", "Temporary housing", 9500, "Per day"), ("lease", "Ending a lease early", 150000, "If renting"), ("sale", "Help with selling a home", 400000, "If they own a home")]


class Example(App):
    def seed(self):
        for code, name, amount, basis in RATES:
            self.put("Relocation rate", {"code": code, "item": name, "amount": amount, "basis": basis})

    def over_limit(self, record):
        return record["estimate"] > LIMIT

    def lines(self, r):
        """The itemized estimate. Whole cents throughout, so the lines always add up to the total."""
        rate = {x["code"]: x["amount"] for x in self.rows("Relocation rate")}
        miles = MILES[tuple(sorted((r["from_location"], r["to_location"])))]
        people, days = int(r["household"]), int(r["temporary_days"])
        out = [("Movers", f"{fmt(rate['movers_base'])}, plus {miles:,} miles for {people}", rate["movers_base"] + round(miles * rate["movers_mile"] * (3 + people) / 4)), ("Travel", f"{people} × {fmt(rate['travel'])}", people * rate["travel"])]
        if days:
            out.append(("Temporary housing", f"{days} days × {fmt(rate['housing'])}", days * rate["housing"]))
        if r["home"] == "Renting":
            out.append(("Ending a lease early", "Fixed amount", rate["lease"]))
        if r["home"] == "Own a home":
            out.append(("Help with selling a home", "Fixed amount", rate["sale"]))
        return out

    def _cost(self, who, r):
        rows = self.read(who, "Relocation cost line", request=r["id"])
        return panel(f"Estimate: {fmt(r['estimate'])}", table(["Item", "How it was worked out", "#Amount"], [*[[x["item"], x["basis"], fmt(x["amount"])] for x in rows], ["Total", "", fmt(sum(x["amount"] for x in rows))]]), notice("Tax isn't included. Relocation money is usually taxable."))

    def _move(self, r):
        return panel(f"{self.name(r['worker'])}: {r['from_location']} to {r['to_location']}", facts(("Status", status(r["status"])), ("Move date", nice(r["move_date"])), ("People moving", str(r["household"])), ("Current home", r["home"]), ("Reason", r["reason"])))

    def screen_plan(self, who, rec):
        mine = [r for r in self.read(who, "Relocation request") if r["worker"] == who and r["status"] != "Replaced"]
        r = self.get(who, "Relocation request", rec) if rec else (mine[-1] if mine else None)
        if r and r["status"] not in ("Draft", "Declined"):
            return [cols([self._move(r), self._cost(who, r)], self.progress(r["id"]), even=True)]
        here = self.sim.workers[who]["location"]
        get = lambda k, d=None: r[k] if r else d  # noqa: E731
        F = lambda n, d=None, **k: self.field("Relocation request", n, value=get(n, d), **k)  # noqa: E731
        ask = form("Plan a move", "estimate", [F("to_location", type="select", options=[[x, x] for x in sorted({x for pair in MILES for x in pair} - {here})]), F("move_date", day(60)), F("household", 1), F("home"), F("temporary_days", 30), F("reason")], "Update the estimate" if r else "See the estimate", intro=f"You're based in {here}. Nothing is sent until you've seen the cost.")
        if not r:
            return [cols([ask], [notice("Fill in the details to see an itemized estimate.")], even=True)]
        if r["status"] == "Declined":
            return [cols([ask], [self._move(r), *self.progress(r["id"])], even=True)]
        steps = ["your manager", "HR"] + (["finance, because it's over $10,000"] if self.over_limit(r) else [])
        return [cols([ask], [self._cost(who, r), panel("Send it", facts(("Approvals", ", then ".join(steps))), buttons(button("Send for approval", "submit", True, id=r["id"])))], even=True)]

    def do_estimate(self, who, v):
        here = self.sim.workers[who]["location"]
        values = {k: v.get(k) for k in ("to_location", "move_date", "household", "home", "temporary_days", "reason")}
        if values["to_location"] == here:
            raise Invalid(f"You're already based in {here}.")
        if any(r["status"] not in ("Draft", "Replaced", "Declined") for r in self.rows("Relocation request", worker=who)):
            raise Invalid("You already have a request in progress.")
        r = self.write(who, "Relocation request", {"worker": who, "from_location": here, **values, "status": "Draft"})
        if r["move_date"] < day(14):
            raise Invalid("The move has to be at least two weeks away.")
        for old in self.rows("Relocation request", worker=who, status="Draft"):
            if old["id"] != r["id"]:
                self.put("Relocation request", {"status": "Replaced"}, old["id"])
        costs = self.lines(r)
        for name, basis, amount in costs:
            self.write(who, "Relocation cost line", {"request": r["id"], "item": name, "basis": basis, "amount": amount})
        self.put("Relocation request", {"estimate": sum(c[2] for c in costs)}, r["id"])
        return {"go": ["plan", r["id"]]}

    def do_submit(self, who, v):
        r = self.get(who, "Relocation request", v.get("id", ""))
        if r["worker"] != who or r["status"] != "Draft":
            raise Invalid("This request was already sent.")
        self.start(who, "Relocation Request Event", r)
        return f"Sent to {self.name(self.sim.workers[who]['manager_id'])}."

    def screen_approve(self, who, rec):
        rows = [r for r in self.read(who, "Relocation request") if r["worker"] != who and r["status"] not in ("Draft", "Replaced")]
        if not rows:
            return [notice("Nothing to approve. Send a request as Casey Lindqvist first. An estimate over $10,000 also reaches finance.")]
        waiting = {e["record"] for e in self.mine(who)}
        r = self.get(who, "Relocation request", rec) if rec else next((r for r in rows if r["id"] in waiting), rows[-1])
        return [cols([panel("Requests", listing([item(self.name(x["worker"]), f"{x['to_location']}, {fmt(x['estimate'])}", x["status"], status(x["status"])["tone"], ["approve", x["id"]], x["id"] == r["id"]) for x in rows]))],
                     [self._move(r), self._cost(who, r), *self.decision(who, r["id"], "Approve this move?"), *self.progress(r["id"])])]

    def service(self, step, record):
        return "Simulated: the moving vendor was notified, and HR was asked to start the location change."

    def screen_rates(self, who, rec):
        rows = self.read(who, "Relocation rate")
        return [cols([panel("Policy amounts", table(["Item", "Basis", "#Amount"], [[r["item"], r["basis"], fmt(r["amount"])] for r in rows]))],
                     [form("Change an amount", "rate", [{"name": "id", "label": "Item", "type": "select", "required": True, "options": [[r["id"], r["item"]] for r in rows]}, self.field("Relocation rate", "amount", label="New amount in dollars")], "Save", intro="Requests that already have an estimate keep their old amounts.")], even=True)]

    def do_rate(self, who, v):
        r = self.write(who, "Relocation rate", {"amount": v.get("amount")}, v.get("id", ""))
        return f"{r['item']} is now {fmt(r['amount'])}."
