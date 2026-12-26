"""Pay question helper. The Payroll Detective explains the change, and this lets the employee send it on with evidence."""
from simulator.engine import (
    App,
    Invalid,
    button,
    buttons,
    cols,
    facts,
    form,
    item,
    listing,
    notice,
    panel,
    plural,
    status,
    table,
)

from portfolio.apps import payroll
from wdkit.money import fmt

KIND = {"fact": "Fact", "inference": "Likely", "unresolved": "Not resolved", "recommendation": "Next step"}


class Example(App):
    def _pay(self, who):
        """Always the caller's own pay. There is no way to ask for someone else's."""
        return payroll.investigate(self.ctx, who)

    def screen_pay(self, who, rec):
        d = self._pay(who)
        if d["status"] != "ok":
            return [notice("You need two payslips before they can be compared.")]
        c = d["comparison"]
        signed = lambda n: ("+" if n > 0 else "") + fmt(n) if n else "no change"  # noqa: E731
        lines = panel("Line by line", table(["Pay line", f"#{c['before']['period']}", f"#{c['after']['period']}", "#Change"], [
            *[[x["component"], fmt(x["before"]), fmt(x["after"]), signed(x["delta"])] for x in c["components"]], ["Net pay", fmt(c["net_before"]), fmt(c["net_after"]), signed(c["net_change"])]]))
        if not c["net_change"]:
            return [notice(f"Your net pay was {fmt(c['net_after'])} in both periods. Nothing changed.", "good"), lines]
        waiting = [q for q in self.read(who, "Pay question") if q["worker"] == who and q["period_after"] == c["after"]["period"] and q["status"] != "Closed"]
        options = [[str(i), s["text"]] for i, s in enumerate(d["answer"]["statements"]) if s["kind"] != "recommendation"]
        ask = notice(f"You already have an open question about this payslip: {waiting[0]['id']}. See 'My questions'.") if waiting else form(
            "Still looks wrong? Ask payroll", "ask", [{"name": "evidence", "label": "Attach this evidence", "type": "checks", "options": options, "help": "Payroll sees only the lines you leave ticked."},
                                                     self.field("Pay question", "question")], "Send to payroll")
        return [cols([{"b": "answer", "title": "What changed", "answer": d["answer"]}], [lines, ask], even=True)]

    def do_ask(self, who, v):
        d = self._pay(who)
        if d["status"] != "ok" or not d["comparison"]["net_change"]:
            raise Invalid("There is no change in pay to ask about.")
        c, lines = d["comparison"], d["answer"]["statements"]
        if any(q["period_after"] == c["after"]["period"] and q["status"] != "Closed" for q in self.rows("Pay question", worker=who)):
            raise Invalid("You already have an open question about this payslip.")
        chosen = v.get("evidence") or []
        if not chosen or any(not str(i).isdigit() or int(i) >= len(lines) for i in chosen):
            raise Invalid("Attach at least one line of evidence, so payroll knows what you mean.")
        q = self.write(who, "Pay question", {"worker": who, "period_before": c["before"]["period"], "period_after": c["after"]["period"], "net_change": c["net_change"], "question": v.get("question")})
        for i in chosen:
            s = lines[int(i)]
            self.write(who, "Pay question evidence", {"question": q["id"], "kind": KIND[s["kind"]], "statement": s["text"], "records": ", ".join(s["cites"])})
        self.start(who, "Pay Question Event", q)
        return {"message": f"Sent to payroll with {plural(len(chosen), 'line')} of evidence.", "go": ["questions", q["id"]]}

    def _detail(self, who, q):
        proof = self.read(who, "Pay question evidence", question=q["id"])
        return [panel(q["question"], facts(("From", self.name(q["worker"])), ("Status", status(q["status"])), ("Pay periods", f"{q['period_before']} to {q['period_after']}"), ("Change in net pay", fmt(q["net_change"]))),
                      {"b": "quote", "text": q["reply"]} if q["reply"] else None),
                panel("Evidence attached", table(["", "Line", "Records"], [[p["kind"], p["statement"], p["records"]] for p in proof]))]

    def screen_questions(self, who, rec):
        mine = [q for q in self.read(who, "Pay question") if q["worker"] == who]
        if not mine:
            return [notice("You haven't asked payroll anything yet. Start from 'My pay'.")]
        q = self.get(who, "Pay question", rec) if rec else mine[-1]
        confirm = None
        if q["status"] == "Answered":
            confirm = panel("Does this answer it?", buttons(button("Yes, close it", "close", True, id=q["id"]), button("I still have a question", "reopen", id=q["id"])))
        return [cols([*self._detail(who, q), confirm], self.progress(q["id"]))]

    def screen_queue(self, who, rec):
        rows = self.read(who, "Pay question")
        if not rows:
            return [notice("No questions yet. Send one as Jordan Ellis to see it arrive here.")]
        q = self.get(who, "Pay question", rec) if rec else next((q for q in rows if q["status"] == "With payroll"), rows[-1])
        left = [panel("Questions", listing([item(self.name(r["worker"]), f"{r['id']}, net pay {fmt(r['net_change'])}", r["status"], status(r["status"])["tone"], ["queue", r["id"]], r["id"] == q["id"]) for r in rows]))]
        reply = form("Reply to the employee", "reply", [self.field("Pay question", "reply", required=True)], "Send reply", {"id": q["id"]}) if q["status"] == "With payroll" else None
        return [cols(left, [*self._detail(who, q), reply, *self.progress(q["id"])])]

    def _step(self, who, id):
        event = next(iter(self.mine(who, id)), None)
        if not event:
            raise Invalid("There is nothing for you to do on this question right now.")
        return event

    def do_reply(self, who, v):
        q = self.get(who, "Pay question", v.get("id", ""))
        event = self._step(who, q["id"])
        if not (v.get("reply") or "").strip():
            raise Invalid("Write a reply first.")
        self.write(who, "Pay question", {"reply": v["reply"]}, q["id"])
        self.complete(who, event["id"])
        return f"Reply sent to {self.name(q['worker'])}."

    def do_close(self, who, v):
        self.complete(who, self._step(who, v.get("id", ""))["id"])
        return "Closed. Thanks for confirming."

    def do_reopen(self, who, v):
        q = self.get(who, "Pay question", v.get("id", ""))
        self.complete(who, self._step(who, q["id"])["id"], "Still has a question")
        self.start(who, "Pay Question Event", q)
        return "Sent back to payroll."
