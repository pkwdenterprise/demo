"""Equipment tracking: hand items out, confirm receipt, and collect them when someone leaves."""
from datetime import date, timedelta

from simulator.engine import (
    App,
    Invalid,
    button,
    cols,
    day,
    days_until,
    facts,
    form,
    item,
    link,
    listing,
    nice,
    notice,
    panel,
    plural,
    stats,
    table,
    tag,
    text,
)

from wdkit.authz import Denied
from wdkit.money import fmt

LAPTOPS = [("14-inch laptop", 142000), ("16-inch laptop", 198500), ("13-inch laptop", 119900)]
TONE = {"Available": "good", "Assigned": "", "In repair": "warn", "Write-off requested": "warn", "Written off": "bad"}
RETURN_DAYS = 7


class Example(App):
    def seed(self):
        n = 0

        def add(kind, model, cost, worker=None, on=None, status=None, **more):
            nonlocal n
            n += 1
            asset = self.put("Asset", {"tag": f"{kind[0]}{4000 + n}", "kind": kind, "model": model, "cost": cost, "status": status or ("Assigned" if worker else "Available")})
            if worker:
                self.put("Asset assignment", {"asset": asset["id"], "worker": worker, "assigned_on": on, "confirmed_on": on, "collected_on": None, "returned_on": None, "condition": None, **more})
            return asset

        newest = {w["worker_id"] for w in sorted((w for w in self.sim.workers.values() if w["status"] == "Active"), key=lambda w: w["hire_date"])[-2:]} | {"21018"}
        for i, (id, w) in enumerate(self.sim.workers.items()):
            if w["status"] != "Active" or id in newest:
                continue
            fresh = id == "21006"
            add("Laptop", *LAPTOPS[i % 3], id, day(-3) if fresh else w["hire_date"], **({"confirmed_on": None} if fresh else {}))
            add("Badge", "Building badge", 1500, id, w["hire_date"])
        for id, kinds in {"21027": ["Laptop", "Badge"], "21028": ["Laptop", "Phone", "Badge"], "21122": ["Badge"]}.items():
            for k in kinds:
                model, cost = {"Laptop": LAPTOPS[1], "Badge": ("Building badge", 1500), "Phone": ("Work phone", 69900)}[k]
                add(k, model, cost, id, self.sim.workers[id]["hire_date"], **({"collected_on": "2026-12-17"} if (id, k) == ("21027", "Badge") else {}))
        for m, c in LAPTOPS * 2:
            add("Laptop", m, c)
        for _ in range(8):
            add("Badge", "Building badge", 1500)
        add("Laptop", *LAPTOPS[0], status="In repair")

    # ---- rules ----
    def _out(self, rows):
        return [r for r in rows if not r["returned_on"] and self.row("Asset", r["asset"])["status"] != "Written off"]

    def _due(self, worker):
        left = self.sim.workers[worker]["termination_date"]
        return (date.fromisoformat(left) + timedelta(days=RETURN_DAYS)).isoformat() if left else None

    def _label(self, asset_id):
        a = self.row("Asset", asset_id)
        return f"{a['model']}, {a['tag']}"

    # ---- leavers ----
    def screen_leavers(self, who, rec):
        rows = [r for r in self._out(self.read(who, "Asset assignment")) if self._due(r["worker"])]
        people = sorted({r["worker"] for r in rows}, key=lambda w: self._due(w))
        if rec and rec not in people:
            if not any(r["worker"] == rec for r in self.read(who, "Asset assignment")):
                raise Denied(f"{self.name(who)} can only see their own team's equipment.")
            rec = None
        late = [r for r in rows if days_until(self._due(r["worker"])) < 0]
        value = sum(self.row("Asset", r["asset"])["cost"] for r in rows)
        top = stats(("Leavers with equipment", str(len(people))), ("Items still out", str(len(rows))), ("Past due", str(len(late)), "bad" if late else ""), ("Replacement cost", fmt(value)))
        if not people:
            return [top, notice("Everything has been returned.", "good")]
        rec = rec or people[0]
        items = []
        for p in people:
            days = -days_until(self._due(p))
            held = sum(r["worker"] == p for r in rows)
            items.append(item(self.name(p), f"Left {nice(self.sim.workers[p]['termination_date'])}. {plural(held, 'item')} out", f"{plural(days, 'day')} late" if days > 0 else "Not due yet", "bad" if days > 0 else "", ["leavers", p], p == rec))
        w, coordinator = self.sim.workers[rec], "Equipment Coordinator" in self.sim.groups(who)
        lines = []
        for r in (r for r in rows if r["worker"] == rec):
            status = self.row("Asset", r["asset"])["status"]
            if status == "Write-off requested":
                actions = [tag("Write-off requested", "warn")]
            elif coordinator:
                actions = [button("Check in", "check_in", True, assignment=r["id"], condition="Good"), button("Damaged", "check_in", assignment=r["id"], condition="Damaged"), link("Can't be recovered", "writeoffs", r["id"])]
            else:
                actions = [button("Mark collected", "collect", True, assignment=r["id"])] if not r["collected_on"] else ["Waiting for check-in"]
            lines.append([self._label(r["asset"]), tag(f"With {self.name(w['manager_id'])} since {nice(r['collected_on'])}", "warn") if r["collected_on"] else tag("With the leaver", "bad"), actions])
        done = [r for r in self.read(who, "Asset assignment", worker=rec) if r["returned_on"]]
        return [top, cols([panel("Leavers", listing(items))], [
            panel(self.name(rec), facts(("Left", nice(w["termination_date"])), ("Due back", nice(self._due(rec))), ("Manager", self.name(w["manager_id"])), ("Location", w["location"])), table(["Item", "Where it is", "Next step"], lines)),
            panel("Already returned", table(["Item", "Returned", "Condition"], [[self._label(r["asset"]), nice(r["returned_on"]), r["condition"]] for r in done])) if done else None])]

    def do_collect(self, who, v):
        r = self.get(who, "Asset assignment", v.get("assignment", ""))
        if self.sim.workers[r["worker"]]["manager_id"] != who:
            raise Denied("Only the leaver's manager can mark an item as collected.")
        if r["collected_on"] or r["returned_on"]:
            raise Invalid("This item was already collected.")
        self.put("Asset assignment", {"collected_on": day()}, r["id"])
        return "Marked as collected. The equipment team will check it in."

    def do_check_in(self, who, v):
        r = self.get(who, "Asset assignment", v.get("assignment", ""))
        if r["returned_on"]:
            raise Invalid("This item was already checked in.")
        if self.row("Asset", r["asset"])["status"] == "Write-off requested":
            raise Invalid("A write-off is waiting for finance. They need to decline it before this can be checked in.")
        self.write(who, "Asset assignment", {"returned_on": day(), "condition": v.get("condition")}, r["id"])
        good = v.get("condition") == "Good"
        self.write(who, "Asset", {"status": "Available" if good else "In repair"}, r["asset"])
        return f"{self._label(r['asset'])} is back and {'available' if good else 'marked for repair'}."

    # ---- assign ----
    def _no_laptop(self):
        have = {r["worker"] for r in self._out(self.rows("Asset assignment")) if self.row("Asset", r["asset"])["kind"] == "Laptop"}
        return sorted((w for w in self.sim.workers.values() if w["status"] == "Active" and w["worker_id"] not in have), key=lambda w: w["name"])

    def screen_assign(self, who, rec):
        waiting = self._no_laptop()
        free = [a for a in self.read(who, "Asset", status="Available")]
        people = sorted((w for w in self.sim.workers.values() if w["status"] == "Active"), key=lambda w: (w not in waiting, w["name"], w["worker_id"]))
        return [cols([panel("No laptop yet", table(["Person", "Team", "Hired"], [[link(w["name"], "assign", w["worker_id"]), w["department"], nice(w["hire_date"])] for w in waiting], "Everyone has a laptop."))], [
            form("Assign an item", "assign", [
                {"name": "worker", "label": "Who is it for?", "type": "select", "required": True, "value": rec, "options": [[w["worker_id"], f"{w['name']}, {w['department']} ({w['worker_id']})"] for w in people]},
                {"name": "asset", "label": "Available item", "type": "select", "required": True, "options": [[a["id"], f"{a['model']}, {a['tag']}"] for a in free]}], "Assign",
                intro="They'll be asked to confirm when it arrives.")], even=True)]

    def do_assign(self, who, v):
        asset, worker = self.get(who, "Asset", v.get("asset", "")), v.get("worker")
        if asset["status"] != "Available":
            raise Invalid(f"{asset['tag']} isn't available any more.")
        if worker not in self.sim.workers or self.sim.workers[worker]["status"] != "Active":
            raise Invalid("Items can only be assigned to active workers.")
        self.write(who, "Asset assignment", {"asset": asset["id"], "worker": worker, "assigned_on": day()})
        self.write(who, "Asset", {"status": "Assigned"}, asset["id"])
        return {"message": f"{asset['model']} {asset['tag']} is assigned to {self.name(worker)}.", "go": ["assign", None]}

    # ---- inventory ----
    def screen_inventory(self, who, rec):
        assets = self.read(who, "Asset")
        states = list(TONE)
        count = lambda k, s: sum(a["kind"] == k and a["status"] == s for a in assets)  # noqa: E731
        fix = [a for a in assets if a["status"] in ("In repair", "Write-off requested", "Written off")]
        held = [r for r in self._out(self.read(who, "Asset assignment")) if r["worker"] == rec] if rec else []
        people = sorted(self.sim.workers.values(), key=lambda w: (w["name"], w["worker_id"]))
        return [stats(("Items", str(len(assets))), ("Total cost", fmt(sum(a["cost"] for a in assets if a["status"] != "Written off"))), ("Receipts not confirmed", str(sum(not r["confirmed_on"] for r in self._out(self.read(who, "Asset assignment")))))),
                panel("By type and status", table(["Type", *("#" + s for s in states)], [[k, *(str(count(k, s)) for s in states)] for k in ("Laptop", "Badge", "Phone")])),
                cols([form("Look up a person", "look_up", [{"name": "worker", "label": "Person", "type": "select", "required": True, "value": rec, "options": [[w["worker_id"], f"{w['name']} ({w['worker_id']})"] for w in people]}], "Show items"),
                      panel(self.name(rec), table(["Item", "Since", "Receipt"], [[self._label(r["asset"]), nice(r["assigned_on"]), tag("Confirmed", "good") if r["confirmed_on"] else tag("Not confirmed", "warn")] for r in held], "Nothing assigned.")) if rec else None],
                     [panel("Needs attention", table(["Item", "Status", "#Cost"], [[f"{a['model']}, {a['tag']}", tag(a["status"], TONE[a["status"]]), fmt(a["cost"])] for a in fix], "Nothing needs attention."))], even=True)]

    def do_look_up(self, who, v):
        return {"go": ["inventory", v.get("worker")]}

    # ---- employee ----
    def screen_mine(self, who, rec):
        rows = [r for r in self._out(self.read(who, "Asset assignment")) if r["worker"] == who]
        fresh = [r for r in rows if not r["confirmed_on"]]
        return [notice(f"Please confirm that you received {plural(len(fresh), 'item')}.", "warn") if fresh else None,
                panel("My equipment", table(["Item", "Type", "Since", "Receipt"], [[self._label(r["asset"]), self.row("Asset", r["asset"])["kind"], nice(r["assigned_on"]),
                                                                                 f"Confirmed {nice(r['confirmed_on'])}" if r["confirmed_on"] else button("I have this", "confirm", True, assignment=r["id"])] for r in rows], "Nothing is assigned to you."),
                      text("If you leave the company, these are due back within 7 days of your last day."))]

    def do_confirm(self, who, v):
        r = self.get(who, "Asset assignment", v.get("assignment", ""))
        if r["worker"] != who:
            raise Denied("Only the person who received an item can confirm it.")
        if not r["confirmed_on"]:
            self.put("Asset assignment", {"confirmed_on": day()}, r["id"])
        return "Thanks. Receipt confirmed."

    # ---- write-offs ----
    def screen_writeoffs(self, who, rec):
        rows = self.read(who, "Asset write-off")
        out = []
        if rec and rec.startswith("ASG") and "Equipment Coordinator" in self.sim.groups(who):
            r = self.get(who, "Asset assignment", rec)
            a = self.row("Asset", r["asset"])
            if a["status"] == "Assigned" and not r["returned_on"]:
                out.append(form("Request a write-off", "write_off", [self.field("Asset write-off", "reason", label="What was tried, and why can't it be recovered?")], "Send to finance", {"assignment": rec},
                                f"{a['model']} {a['tag']}, last held by {self.name(r['worker'])}. Replacement cost {fmt(a['cost'])}."))
        for r in rows:
            out.append(cols([panel(self._label(r["asset"]), facts(("Status", tag(r["status"], {"Approved": "good", "Declined": "bad"}.get(r["status"], "warn"))), ("Last held by", self.name(r["worker"])), ("Amount", fmt(r["amount"])), ("Reason", r["reason"]))),
                             *self.decision(who, r["id"], "Approve this loss?")], self.progress(r["id"]), even=True))
        return out or [notice("No write-offs have been requested. Coordinators can start one from 'Collect from leavers'.")]

    def do_write_off(self, who, v):
        r = self.get(who, "Asset assignment", v.get("assignment", ""))
        asset = self.get(who, "Asset", r["asset"])
        if r["returned_on"] or asset["status"] != "Assigned":
            raise Invalid("This item can't be written off.")
        w = self.write(who, "Asset write-off", {"asset": asset["id"], "worker": r["worker"], "amount": asset["cost"], "reason": v.get("reason")})
        self.write(who, "Asset", {"status": "Write-off requested"}, asset["id"])
        self.start(who, "Asset Write-off Event", w)
        return {"message": "Sent to finance for approval.", "go": ["writeoffs", None]}

    def service(self, step, record):
        self.put("Asset", {"status": "Written off"}, record["asset"])
        return "The item was closed and its cost recorded as lost."

    def finished(self, event, approved):
        if not approved:
            self.put("Asset", {"status": "Assigned"}, self.row("Asset write-off", event["record"])["asset"])
