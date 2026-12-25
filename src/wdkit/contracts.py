"""Compares two versions of an XML schema and says which changes break existing integrations."""
from dataclasses import asdict, dataclass
from pathlib import Path

from lxml import etree

XS = "{http://www.w3.org/2001/XMLSchema}"


@dataclass(frozen=True)
class Change:
    path: str
    kind: str
    breaking: bool
    before: str
    after: str

    def dict(self):
        return asdict(self)


def _owner(node) -> str:
    names = [a.get("name") for a in node.iterancestors() if a.get("name")]
    return "/".join(reversed(names))


def _local(name: str | None) -> str:
    return (name or "").split(":")[-1]


def describe(path: Path) -> dict:
    """Flatten a WSDL or XSD into elements and allowed values, keyed by path."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
    tree = etree.parse(str(path), parser)
    elements, enums, patterns = {}, {}, {}
    for e in tree.iter(f"{XS}element", f"{XS}attribute"):
        name, owner = e.get("name") or _local(e.get("ref")), _owner(e)
        if not name or not owner:
            continue
        is_attribute = e.tag == f"{XS}attribute"
        elements[f"{owner}/{'@' if is_attribute else ''}{name}"] = {
            "type": _local(e.get("type")) or "inline",
            "required": e.get("use") == "required" if is_attribute else e.get("minOccurs", "1") != "0",
            "max": e.get("maxOccurs", "1"),
        }
    for t in tree.iter(f"{XS}simpleType"):
        name = t.get("name") or _owner(t)
        if values := [v.get("value") for v in t.iter(f"{XS}enumeration")]:
            enums[name] = values
        if found := [v.get("value") for v in t.iter(f"{XS}pattern")]:
            patterns[name] = found
    return {"elements": elements, "enums": enums, "patterns": patterns}


def diff(old: dict, new: dict) -> list[Change]:
    out = []
    a, b = old["elements"], new["elements"]
    # A required field only breaks callers if the type that holds it was already in use.
    known = {path.rsplit("/", 1)[0] for path in a}
    word = lambda required: "required" if required else "optional"  # noqa: E731
    for path in sorted(a.keys() | b.keys()):
        if path not in b:
            out.append(Change(path, "removed", True, word(a[path]["required"]), "gone"))
        elif path not in a:
            out.append(Change(path, "added", b[path]["required"] and path.rsplit("/", 1)[0] in known, "absent", word(b[path]["required"])))
        else:
            x, y = a[path], b[path]
            if x["required"] != y["required"]:
                out.append(Change(path, "requirement changed", y["required"], word(x["required"]), word(y["required"])))
            if x["type"] != y["type"]:
                out.append(Change(path, "type changed", True, x["type"], y["type"]))
            if x["max"] != y["max"]:
                limit = lambda v: float("inf") if v == "unbounded" else int(v)  # noqa: E731
                out.append(Change(path, "limit changed", limit(y["max"]) < limit(x["max"]), x["max"], y["max"]))
    for kind in ("enums", "patterns"):
        for name in sorted(old[kind].keys() & new[kind].keys()):
            before, after = old[kind][name], new[kind][name]
            if kind == "patterns":
                if before != after:
                    out.append(Change(name, "pattern changed", True, " | ".join(before), " | ".join(after)))
                continue
            out += [Change(name, "value removed", True, v, "gone") for v in before if v not in after]
            out += [Change(name, "value added", False, "absent", v) for v in after if v not in before]
    return out
