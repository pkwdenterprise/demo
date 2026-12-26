"""Access request with impact preview. The Security Detective tests each change on a copy and counts what it opens."""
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
    plural,
    status,
    table,
    tag,
)

from portfolio.apps import security

HIGH = 20


class Example(App):
    def high_impact(self, record):
        return record["records_opened"] > HIGH

    def _check(self, r):
        return security.investigate(self.ctx, r["requester"], r["action"], r["data"], r["record_for"])

    def screen_request(self, who, rec):
        mine = [r for r in self.read(who, "Access request") if r["requester"] == who]
        people = sorted((w for w in self.sim.workers.values() if w["status"] == "Active" and w["worker_id"] != who), key=lambda w: (w["name"], w["worker_id"]))
        r = self.get(who, "Access request", rec) if rec else None
        get = lambda k, default=None: r[k] if r else default  # noqa: E731
        F = lambda name, value: self.field("Access request", name, value=value)  # noqa: E731
        ask = form("What do you need?", "preview", [
            F("action", get("action", "view")), F("data", get("data", "Compensation")),
            {**F("record_for", get("record_for", "21014")), "type": "select", "options": [[w["worker_id"], f"{w['name']}, {w['department']}"] for w in people]},
            F("until", get("until", day(30))), F("reason", get("reason"))], "Preview the impact", intro="Nothing is sent until you choose a change.")
        history = panel("My requests", listing([item(f"{x['action'].capitalize()} {x['data'].lower()} for {self.name(x['record_for'])}", x["id"], x["status"], status(x["status"])["tone"], ["request", x["id"]], x["id"] == rec) for x in reversed(mine)])) if mine else None
        if not r:
            return [cols([ask, history], [notice("Fill in the request to see what each change would open.")], even=True)]
        d, right = self._check(r), []
        if r["status"] == "Draft":
            if d["decision"]["allowed"]:
                right.append(notice("You already have this access, so there is nothing to request.", "good"))
            else:
                right.append({"b": "answer", "title": "Why you can't see it now", "answer": d["answer"]})
                if d["options"]:
                    right.append(panel("Changes that would work", table(["Change", "#Records opened", "Also opens", ""], [
                        [o["label"], str(o["new_records"]), ", ".join(o["also_opens"]) or "nothing else", tag("Too broad", "bad") if o["broad"] else button("Request this", "submit", o is d["options"][0], id=r["id"], change=o["id"])] for o in d["options"]])))
        else:
            right += [self._summary(r), *self.progress(r["id"])]
        return [cols([ask, history], right, even=True)]

    def _summary(self, r):
        high = self.high_impact(r)
        return panel(f"{self.name(r['requester'])}: {r['action']} {r['data'].lower()} for {self.name(r['record_for'])}", facts(
            ("Status", status(r["status"])), ("Change", r["change"]), ("Records opened", tag(f"{r['records_opened']:g} more", "bad" if high else "good")), ("Also opens", r["also_opens"] or "nothing else"), ("Reason", r["reason"]), ("Needed until", nice(r["until"]))))

    def do_preview(self, who, v):
        values = {k: v.get(k) for k in ("action", "data", "record_for", "reason", "until")}
        if (values["until"] or "") <= day():
            raise Invalid("'Needed until' has to be a future date.")
        r = self.write(who, "Access request", {"requester": who, **values, "status": "Draft"})
        return {"go": ["request", r["id"]]}

    def do_submit(self, who, v):
        r = self.get(who, "Access request", v.get("id", ""))
        if r["requester"] != who or r["status"] != "Draft":
            raise Invalid("This request was already sent.")
        choice = next((o for o in self._check(r)["options"] if o["id"] == v.get("change")), None)
        if not choice:
            raise Invalid("That change isn't available any more. Preview it again.")
        if choice["broad"]:
            raise Invalid("That change is too broad to request here.")
        r = self.write(who, "Access request", {"change": choice["label"], "change_key": choice["id"], "records_opened": choice["new_records"], "also_opens": ", ".join(choice["also_opens"]) or None}, r["id"])
        self.start(who, "Access Request Event", r)
        return f"Sent for approval. It would open {plural(choice['new_records'], 'record')}."

    def screen_approve(self, who, rec):
        rows = [r for r in self.read(who, "Access request") if r["status"] != "Draft"]
        if not rows:
            return [notice("No requests yet. Send one as Dana Whitfield to see it here.")]
        waiting = {e["record"] for e in self.mine(who)}
        r = self.get(who, "Access request", rec) if rec else next((r for r in rows if r["id"] in waiting), rows[-1])
        act = None
        if any(self.open_step(e)["type"] == "Action" for e in self.mine(who, r["id"])):
            act = panel("Make the change", notice("In a real tenant you would do this in Workday. Here it updates the simulated security setup."), buttons(button("I've made the change", "apply", True, id=r["id"])))
        return [cols([panel("Requests", listing([item(self.name(x["requester"]), f"{x['data']}, {plural(int(x['records_opened']), 'record')}", x["status"], status(x["status"])["tone"], ["approve", x["id"]], x["id"] == r["id"]) for x in rows]))],
                     [self._summary(r), *self.decision(who, r["id"], "Approve this access?"), act, *self.progress(r["id"])])]

    def do_apply(self, who, v):
        r = self.get(who, "Access request", v.get("id", ""))
        event = next(iter(self.mine(who, r["id"])), None)
        if not event or self.open_step(event)["type"] != "Action":
            raise Invalid("This request isn't ready for that step.")
        choice = next((o for o in self._check(r)["options"] if o["id"] == r["change_key"]), None)
        if not choice or choice["new_records"] != r["records_opened"]:
            raise Invalid("The security setup changed since this was approved, so the impact is different. Ask for a new request.")
        security.commit(self.ctx, choice["change"])
        self.complete(who, event["id"])
        return f"{self.name(r['requester'])} now has access, until {nice(r['until'])}."
