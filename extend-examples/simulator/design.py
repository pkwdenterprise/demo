"""Loads an app's design and checks it against the limits Workday publishes for Extend."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TYPES = {"TEXT", "DATE", "BOOLEAN", "DECIMAL", "CURRENCY", "SINGLE_INSTANCE", "MULTI_INSTANCE", "ATTACHMENT"}
DELIVERED = {"WORKER": "Worker", "ORGANIZATION": "Organization", "LOCATION": "Location"}
GROUPS = {
    "Employee As Self": "Self-service", "Manager": "Role-based, constrained to their organization", "HR Partner": "Role-based, constrained to their organization",
    "Finance Partner": "Role-based, constrained to their organization", "Payroll Specialist": "User-based", "Security Administrator": "User-based",
    "Equipment Coordinator": "User-based", "Case Specialist": "User-based", "Executive": "Role-based, constrained to their organization",
}
# Per business object, except delivered links, which are per app. From Workday's Extend course manuals.
LIMITS = {"fields": 50, "derived": 40, "instance": 10, "indexed": 5, "delivered": 25}


def load(folder: Path) -> dict:
    d = yaml.safe_load((folder / "design.yaml").read_text())
    d["folder"] = folder.name
    for key in ("objects", "domains", "security", "processes", "orchestrations", "reads", "confirm"):
        d.setdefault(key, [])
    for o in d["objects"]:
        o.setdefault("derived", [])
        for f in o["fields"]:
            plain = f["name"].replace("_", " ").capitalize()
            f.setdefault("label", plain)
            # A form can ask a question, but the data model needs a name.
            f["title"] = plain if f["label"].endswith("?") else f["label"]
    for s in d["security"]:
        s["rows"] = scope_text(d, s)
    d["checks"] = check(d)
    return d


def scope_text(d: dict, rule: dict) -> str:
    kind, _, path = rule["scope"].partition(":")
    labels = {f["name"]: f["title"][0].lower() + f["title"][1:] for o in d["objects"] for f in o["fields"]}
    words = "'s ".join(labels.get(p, p) for p in path.split("."))
    return {"all": "All records", "self": f"Where they are the {words}", "reports": f"Where the {words} reports to them", "assigned": "Records with a step assigned to them"}[kind]


def instance_fields(o: dict) -> list[dict]:
    return [f for f in o["fields"] if f["type"].endswith("_INSTANCE")]


def check(d: dict) -> list[dict]:
    """Every rule the design has to pass. The simulator refuses to start if one fails."""
    out, objects = [], {o["name"]: o for o in d["objects"]}
    domains = {x["name"] for x in d["domains"]}

    def rule(text, ok):
        out.append({"rule": text, "ok": bool(ok)})

    most = lambda count: max((count(o) for o in objects.values()), default=0)  # noqa: E731
    n = most(lambda o: len(o["fields"]))
    rule(f"Fields: {n} on the largest object, limit {LIMITS['fields']}", n <= LIMITS["fields"])
    n = most(lambda o: len(o["derived"]))
    rule(f"Derived fields: {n} on the largest object, limit {LIMITS['derived']}", n <= LIMITS["derived"])
    n = most(lambda o: len(instance_fields(o)))
    rule(f"Links to other objects: {n} on the largest object, limit {LIMITS['instance']}", n <= LIMITS["instance"])
    n = most(lambda o: sum(bool(f.get("indexed")) for f in o["fields"]))
    rule(f"Indexed fields: {n} on the largest object, limit {LIMITS['indexed']}", n <= LIMITS["indexed"])
    n = sum(f["target"] in DELIVERED for o in objects.values() for f in instance_fields(o))
    rule(f"Links to delivered Workday objects: {n} in the app, limit {LIMITS['delivered']}", n <= LIMITS["delivered"])
    rule("Every field has a supported type, and every link points to an object that exists",
         all(f["type"] in TYPES and (not f["type"].endswith("_INSTANCE") or f["target"] in objects or f["target"] in DELIVERED) for o in objects.values() for f in o["fields"]))
    used = {o["domain"] for o in objects.values()} | {f["domain"] for o in objects.values() for f in o["fields"] if "domain" in f}
    rule("Every object is secured by a domain, and every domain has a policy", used == domains and domains == {s["domain"] for s in d["security"]})
    groups = {s["group"] for s in d["security"]} | {g for s in d["screens"] for g in s["for"]}
    groups |= {s["by"][6:] for p in d["processes"] for s in p["steps"] if s["by"].startswith("group:")}
    rule("Every security group is defined", groups <= set(GROUPS))

    def reachable(o, path):
        head, _, rest = path.partition(".")
        f = next((f for f in o["fields"] if f["name"] == head), None)
        if not f or not f["type"].endswith("_INSTANCE"):
            return False
        return not rest or ("." not in rest and f["target"] in objects and reachable(objects[f["target"]], rest))

    rule("Row security follows at most one link", all(
        s["scope"] in ("all", "assigned") or all(reachable(o, s["scope"].partition(":")[2]) for o in objects.values()
                                                 if o["domain"] == s["domain"] or any(f.get("domain") == s["domain"] for f in o["fields"]))
        for s in d["security"]))
    rule("Each process starts at step a and uses one letter per step", all([s["id"] for s in p["steps"]] == [chr(97 + i) for i in range(len(p["steps"]))] for p in d["processes"]))
    return out


BY = {"starter": "Person who started it", "system": "Workday"}


def by_text(by: str) -> str:
    kind, _, rest = by.partition(":")
    return BY.get(by) or {"group": rest, "manager": f"Manager of the {rest.replace('_', ' ')}", "field": rest.replace("_", " ").capitalize()}[kind]


def markdown(d: dict) -> str:
    """DESIGN.md: the same design, readable on GitHub."""
    row = lambda *c: "| " + " | ".join(str(x) if x not in (None, "") else " " for x in c) + " |"  # noqa: E731
    table = lambda heads, rows: "\n".join([row(*heads), row(*["---"] * len(heads)), *[row(*r) for r in rows]])  # noqa: E731
    out = [f"# {d['name']}: Extend design", f"> **Simulated.** {NOTE}", d["summary"], "Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`."]
    out += ["## Data model"]
    if d["reads"]:
        out += ["**Read from Workday, never copied into the app**", table(["Data", "How"], [(r["data"], r["how"]) for r in d["reads"]])]
    for o in d["objects"]:
        rows = [(f["title"], f["type"] + (f" → {DELIVERED.get(f['target'], f['target'])}" if "target" in f else ""), "Yes" if f.get("required") else "", field_note(f)) for f in o["fields"]]
        rows += [(f["name"], f"Derived {f['type']}", "", f["rule"]) for f in o["derived"]]
        out += [f"### {o['name']}", f"{o['about']} Secured by **{o['domain']}**.", table(["Field", "Type", "Required", "Notes"], rows)]
    out += ["## Screens", table(["Screen", "Who sees it", "What it does"], [(s["name"], ", ".join(s["for"]), s["does"]) for s in d["screens"]])]
    out += ["## Approvals"]
    if d.get("no_process"):
        out.append(d["no_process"])
    for p in d["processes"]:
        out += [f"### {p['name']}", f"Runs on **{p['object']}**.", table(["Step", "Type", "What happens", "Who", "Condition"], [(s["id"], s["type"], s["name"], by_text(s["by"]), s.get("when_text")) for s in p["steps"]])]
    out += ["## Security", table(["Domain", "Protects"], [(x["name"], x["protects"]) for x in d["domains"]]),
            table(["Domain", "Security group", "Access", "Which records"], [(s["domain"], s["group"], s["access"].capitalize(), s["rows"]) for s in d["security"]])]
    if d["orchestrations"]:
        out += ["## Orchestrations", table(["Name", "Starts", "Does"], [(o["name"], o["starts"], o["does"]) for o in d["orchestrations"]])]
    out += ["## Checks", "\n".join(f"- {c['rule']}" for c in d["checks"])]
    out += ["## To confirm in a real tenant", "\n".join(f"- {c}" for c in d["confirm"])]
    return "\n\n".join(out) + "\n"


def field_note(f: dict) -> str:
    notes = [f"Asked as \"{f['label']}\"" if f["label"] != f["title"] else None, f.get("note"), f"One of: {', '.join(f['choices'])}." if "choices" in f else None, "Indexed." if f.get("indexed") else None, f"Secured separately by {f['domain']}." if "domain" in f else None]
    return " ".join(n.rstrip(".") + "." for n in notes if n)


NOTE = "This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data."
