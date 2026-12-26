"""7. Security Detective: why was access refused, and what is the smallest change that would allow it?

A simulated policy engine. Order of precedence: an explicit deny wins, then an allow whose scope covers
the target, otherwise the answer is no.
"""
import copy
import json

from wdkit.explain import Bundle, Statement

from ..context import Context
from ..questions import find_workers


def load(ctx: Context) -> dict:
    row = ctx.store.one("SELECT * FROM security_config")
    config = {k: json.loads(row[k]) for k in ("orgs", "groups", "policies")}
    config["workers"] = {w["worker_id"]: w for w in ctx.store.query("SELECT worker_id, name, department_id, status FROM worker")}
    return config


def _covers(config: dict, org: str | None, target_org: str) -> bool:
    if org is None:
        return True
    parents = {o["id"]: o["parent"] for o in config["orgs"]}
    while target_org:
        if target_org == org:
            return True
        target_org = parents[target_org]
    return False


def _org_name(config: dict, org: str) -> str:
    return next(o["name"] for o in config["orgs"] if o["id"] == org)


def decide(config: dict, user: str, action: str, domain: str, target: str) -> dict:
    """The decision and every rule that was looked at on the way."""
    groups = {g["id"]: g for g in config["groups"]}
    workers, trace = config["workers"], []
    if workers[user]["status"] != "Active":
        return {"allowed": False, "reason": "inactive", "trace": [{"check": "Account is active", "result": "fail"}]}
    trace.append({"check": "Account is active", "result": "pass"})
    held = [(g, m) for g in groups.values() for m in g["members"] if m["worker_id"] == user]
    rules = [p for p in config["policies"] if p["domain"] == domain and action in p["actions"]]
    hits = [(p, g, m) for p in rules for g, m in held if g["id"] == p["group"]]
    for p, g, m in hits:
        if p["effect"] == "deny" and _covers(config, m["org"], workers[target]["department_id"]):
            trace.append({"check": f"{g['name']} blocks {domain}", "result": "fail", "policy": p["id"], "group": g["id"]})
            return {"allowed": False, "reason": "denied", "policy": p["id"], "group": g["id"], "trace": trace}
    trace.append({"check": "No rule blocks this", "result": "pass"})
    for p, g, m in hits:
        if p["effect"] != "allow":
            continue
        inside = _covers(config, m["org"], workers[target]["department_id"])
        scope = "everyone" if m["org"] is None else _org_name(config, m["org"])
        trace.append({"check": f"{g['name']} can {action} {domain} for {scope}", "result": "pass" if inside else "out of scope", "policy": p["id"], "group": g["id"], "org": m["org"]})
        if inside:
            return {"allowed": True, "reason": "allowed", "policy": p["id"], "group": g["id"], "trace": trace}
    reason = "out_of_scope" if any(t["result"] == "out of scope" for t in trace) else "no_permission"
    if reason == "no_permission":
        names = ", ".join(g["name"] for g, _ in held) or "no groups"
        trace.append({"check": f"A group they hold ({names}) can {action} {domain}", "result": "fail"})
    return {"allowed": False, "reason": reason, "trace": trace}


def _access(config: dict, action: str, domain: str) -> set[tuple[str, str]]:
    """Every (user, target) pair allowed for this action, across everyone who holds a group."""
    users = {m["worker_id"] for g in config["groups"] for m in g["members"]}
    return {(u, t) for u in users for t in config["workers"] if decide(config, u, action, domain, t)["allowed"]}


def apply_change(config: dict, change: dict) -> dict:
    new = {**config, "groups": copy.deepcopy(config["groups"]), "policies": copy.deepcopy(config["policies"])}
    if change["type"] == "assign":
        next(g for g in new["groups"] if g["id"] == change["group"])["members"].append({"worker_id": change["user"], "org": change["org"]})
    elif change["type"] == "extend_policy":
        new["policies"].append({"id": f"DP-{len(new['policies']) + 1:02d}", "domain": change["domain"], "group": change["group"], "actions": [change["action"]], "effect": "allow"})
    else:
        raise ValueError("unknown change")
    return new


def options(config: dict, user: str, action: str, domain: str, target: str) -> list[dict]:
    """Try each possible change on a copy, keep the ones that work, and rank them by how much else they open."""
    org = config["workers"][target]["department_id"]
    held = {g["id"] for g in config["groups"] for m in g["members"] if m["worker_id"] == user}
    allowed = {p["group"] for p in config["policies"] if p["domain"] == domain and action in p["actions"] and p["effect"] == "allow"}
    changes = []
    for g in config["groups"]:
        if g["id"] in allowed:
            scope = org if g["constrained"] else None
            place = f"for {_org_name(config, org)} only" if scope else "for everyone"
            changes.append((g, {"type": "assign", "group": g["id"], "user": user, "org": scope}, f"Assign the {g['name']} role {place}"))
        elif g["id"] in held:
            changes.append((g, {"type": "extend_policy", "group": g["id"], "domain": domain, "action": action}, f"Let all {g['name']}s {action} {domain}"))
    before, out = _access(config, action, domain), []
    names = config["workers"]
    for g, change, label in changes:
        new = apply_change(config, change)
        if not decide(new, user, action, domain, target)["allowed"]:
            continue
        opened = _access(new, action, domain) - before
        # Being in a group can open other data too, not only the domain that was asked about.
        others = sorted({p["domain"] for p in config["policies"] if change["type"] == "assign" and p["group"] == g["id"] and p["effect"] == "allow" and p["domain"] != domain})
        out.append({"label": label, "change": change, "new_records": len(opened), "people_affected": len({u for u, _ in opened}),
                    "also_opens": others, "broad": g["broad"] or change.get("org", "") is None,
                    "id": "-".join(str(v) for v in change.values()), "user_name": names[user]["name"]})
    return sorted(out, key=lambda o: (o["broad"], o["new_records"], len(o["also_opens"]), o["label"]))


def investigate(ctx: Context, user: str, action: str, domain: str, target: str) -> dict:
    config = load(ctx)
    if user not in config["workers"] or target not in config["workers"]:
        raise KeyError("worker")
    if domain not in {p["domain"] for p in config["policies"]} or action not in ("view", "modify"):
        raise KeyError("domain")
    d = decide(config, user, action, domain, target)
    U, T = config["workers"][user], config["workers"][target]
    org = _org_name(config, T["department_id"])
    b, draft = Bundle(), []
    A = b.add("REQUEST", "Access request", f"{action} {domain}", user=U["name"], target=T["name"], target_organization=org)
    held = [{"group": g["name"], "scope": "everyone" if m["org"] is None else _org_name(config, m["org"])} for g in config["groups"] for m in g["members"] if m["worker_id"] == user]
    G = b.add(f"GROUPS-{user}", "Security groups", f"Groups held by {U['name']}", groups=held)
    rules = [p for p in config["policies"] if p["domain"] == domain and action in p["actions"]]
    names = {g["id"]: g["name"] for g in config["groups"]}
    P = {p["id"]: b.add(p["id"], "Domain policy", f"{names[p['group']]}: {p['effect']} {action} {domain}") for p in rules}
    choices: list[dict] = []
    if d["allowed"]:
        draft.append(Statement("fact", f"{U['name']} can {action} this, through the {names[d['group']]} group.", (P[d["policy"]], G)))
    elif d["reason"] == "inactive":
        draft.append(Statement("fact", f"{U['name']} is no longer an active worker, so all access is refused.", (A,)))
    elif d["reason"] == "denied":
        draft.append(Statement("fact", f"The {names[d['group']]} group explicitly blocks {domain}. A block overrides every other permission.", (P[d["policy"]], G)))
        draft.append(Statement("recommendation", f"Ask the group's owner whether {U['name']} should still be in {names[d['group']]}. Adding other permissions won't help.", (P[d["policy"]], G)))
    else:
        if d["reason"] == "out_of_scope":
            for t in d["trace"]:
                if t["result"] == "out of scope":
                    draft.append(Statement("fact", f"{U['name']} holds {names[t['group']]}, which can {action} {domain}, but only for {_org_name(config, t['org'])}. {T['name']} is in {org}.", (P[t["policy"]], G, A)))
        else:
            draft.append(Statement("fact", f"None of the groups {U['name']} holds can {action} {domain}.", (G, *P.values())))
        choices = options(config, user, action, domain, target)
        safe = [c for c in choices if not c["broad"]]
        others = sorted({config["workers"][u]["name"] for u, t in _access(config, action, domain) if t == target})
        if others:
            holders = b.add("HAS-ACCESS", "Access check", f"Who can already {action} this", people=others)
            draft.append(Statement("recommendation", f"If this is a one-time need, change nothing and ask someone who already has access: {', '.join(others)}.", (holders,)))
        if safe:
            best = safe[0]
            C = b.add("OPTION-1", "Tested change", best["label"], new_records=best["new_records"], also_opens=best["also_opens"])
            draft.append(Statement("recommendation", f"If the need is ongoing, the smallest change is: {best['label']}. It opens {best['new_records']} more worker records.", (C,)))
    people = [(user, U["name"]), (target, T["name"])] + [(i, w["name"]) for i, w in config["workers"].items()]
    return {"decision": d, "request": {"user": user, "user_name": U["name"], "action": action, "domain": domain, "target": target, "target_name": T["name"], "organization": org},
            "options": choices, "answer": ctx.explainer.explain(b, draft, people)}


def parse(ctx: Context, question: str) -> dict:
    """Pull user, action, data and target out of a typed question. Anything missing is reported, not guessed."""
    config, low = load(ctx), question.lower()
    people = sorted(find_workers(ctx, question), key=lambda w: min((low.find(x) for x in (w["name"].lower(), w["worker_id"]) if x in low), default=0))
    domains = sorted({p["domain"] for p in config["policies"]})
    words = {"Compensation": ["compensation", "salary", "pay rate"], "Payroll results": ["payroll", "payslip", "pay results"], "Time off": ["time off", "leave", "absence"], "Worker profile": ["profile", "record", "details"]}
    domain = next((d for d in domains if any(w in low for w in words.get(d, [d.lower()]))), None)
    missing = []
    if len(people) != 2:
        missing.append("exactly two people: who needs access, then whose record it is. Shared names need a worker ID")
    if not domain:
        missing.append(f"the kind of data ({', '.join(domains)})")
    if missing:
        return {"status": "clarify", "message": "I need " + ", and ".join(missing) + "."}
    action = "modify" if any(w in low for w in ("modify", "change", "edit", "update")) else "view"
    return {"status": "ok", "user": people[0]["worker_id"], "action": action, "domain": domain, "target": people[1]["worker_id"]}


def affects(ctx: Context, change: dict) -> list[str]:
    """Everyone whose own access the change would alter."""
    if change["type"] == "assign":
        return [change["user"]]
    return [m["worker_id"] for g in load(ctx)["groups"] if g["id"] == change["group"] for m in g["members"]]


def commit(ctx: Context, change: dict) -> dict:
    """Runs after approval. Changes the simulated configuration only."""
    config = apply_change(load(ctx), change)
    ctx.store.replace_table("security_config", [{k: config[k] for k in ("orgs", "groups", "policies")}])
    return {"message": "The simulated security configuration was updated. Check access again to see the new result."}
