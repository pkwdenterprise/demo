"""5. Integration Failure Detective: classify a failed run, fix what can be proven, and replay it safely."""
import difflib
import hashlib
import json
import re
from datetime import datetime

from lxml import etree

from wdkit import xmlsafe
from wdkit.explain import Bundle, Statement
from wdkit.paths import CONTRACTS

from ..context import Context

X = "urn:larkfield:worker-export"
LABELS = {
    "mapping": "Mapping error", "transport": "Vendor unavailable", "auth": "Sign-in failed", "rate_limit": "Rate limit",
    "schema": "Invalid file format", "business": "Rejected by a business rule", "unknown": "Unknown",
}
RETRYABLE = {"transport", "auth", "rate_limit"}


def _runs(ctx: Context) -> list[dict]:
    return [{**r, "logs": json.loads(r["logs"])} for r in ctx.store.query("SELECT * FROM integration_run ORDER BY started_at DESC")]


def schema_errors(payload: str) -> list[dict]:
    schema = xmlsafe.load_schema(CONTRACTS / "simulated" / "worker_export_v1.xsd")
    try:
        root = xmlsafe.parse(payload)
    except (etree.XMLSyntaxError, xmlsafe.UnsafeXML) as exc:
        return [{"line": None, "message": str(exc)}]
    if schema.validate(root):
        return []
    return [{"line": e.line, "message": e.message.replace(f"{{{X}}}", "")} for e in schema.error_log if "is not a valid value of the atomic type" in e.message or "SCHEMAV_ELEMENT" in e.type_name]


def classify(run: dict, errors: list[dict]) -> str:
    status, response = run["http_status"], run["response"]
    if status in (401, 403):
        return "auth"
    if status == 429:
        return "rate_limit"
    if status in (502, 503, 504):
        return "transport"
    if "faultcode" in response and "validationError" in response:
        return "business"
    if "Invalid reference" in response:
        return "mapping"
    if errors:
        return "schema"
    return "unknown"


def list_runs(ctx: Context) -> list[dict]:
    out = []
    for r in _runs(ctx):
        kind = classify(r, schema_errors(r["payload"]))
        out.append({**{k: r[k] for k in ("run_id", "name", "started_at", "http_status")}, "kind": kind, "label": LABELS[kind]})
    return out


def diagnose(ctx: Context, run_id: str) -> dict:
    run = next((r for r in _runs(ctx) if r["run_id"] == run_id), None)
    if not run:
        raise KeyError(run_id)
    errors = schema_errors(run["payload"])
    kind = classify(run, errors)
    b, draft, fixed, highlights = Bundle(), [], None, []
    R = b.add(run_id, "Integration run", run["name"], http_status=run["http_status"], response=run["response"], correlation_id=run["correlation_id"], mapping_version=run["mapping_version"])
    related = [entry for entry in run["logs"] if entry["correlation_id"] == run["correlation_id"]]
    L = [b.add(entry["log_id"], "Run log", entry["message"], at=entry["at"]) for entry in related]
    say = lambda kind_, text, *c: draft.append(Statement(kind_, text, c))  # noqa: E731

    if kind == "mapping":
        code = re.search(r"CostCenter (\S+)", run["response"]).group(1)
        root = xmlsafe.parse(run["payload"])
        hits = [n for n in root.iter(f"{{{X}}}CostCenter") if n.text == code]
        highlights = [n.sourceline for n in hits]
        F = b.add(f"{run_id}-FIELD", "Payload", f"CostCenter = {code}", lines=highlights, records=len(hits))
        say("fact", f"The vendor rejected the file because cost center {code} isn't valid. It appears in {len(hits)} records, on lines {' and '.join(map(str, highlights))}.", R, F)
        versions = ctx.config["mappings"]["cost_centers"]
        latest = max(versions)
        entry = versions[latest].get(code)
        if entry and latest > run["mapping_version"]:
            M = b.add(f"MAP-{latest}-{code}", "Mapping table", entry["note"], version=latest, change_from=code, change_to=entry["to"])
            say("inference", f"The run used mapping version {run['mapping_version']}. Version {latest} replaces {code} with {entry['to']}, so the run probably used an outdated table.", R, M)
            for n in hits:
                n.text = entry["to"]
            fixed = etree.tostring(root, encoding="unicode")
            say("recommendation", f"Change {code} to {entry['to']}, test it, then replay the file with mapping version {latest}.", F, M)
        else:
            say("unresolved", f"No mapping entry replaces {code}.", F)
    elif kind == "schema":
        E = b.add(f"{run_id}-XSD", "Schema check", "Payload against worker_export_v1.xsd", errors=errors)
        highlights = [e["line"] for e in errors if e["line"]]
        say("fact", f"The file doesn't match the agreed format: {errors[0]['message'].rstrip('.')} (line {errors[0]['line']}).", E)
        root, repairs = xmlsafe.parse(run["payload"]), 0
        for node in root.iter(f"{{{X}}}HireDate"):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", node.text or ""):
                continue
            wid = node.getparent().findtext(f"{{{X}}}EmployeeID")
            hr = ctx.store.one("SELECT hire_date FROM worker WHERE worker_id=?", (wid,))
            readings = set()
            for pattern in ("%m/%d/%Y", "%d/%m/%Y"):
                try:
                    readings.add(datetime.strptime(node.text, pattern).date().isoformat())
                except (ValueError, TypeError):
                    pass
            if hr and hr["hire_date"] in readings:
                H = b.add(f"HR-{wid}", "Workday HR", "Hire date in HR", hire_date=hr["hire_date"], payload_value=node.text)
                say("inference", f"{node.text} is the same day as the hire date in HR, {hr['hire_date']}, written in another format.", E, H)
                say("recommendation", f"Write the date as {hr['hire_date']}, test it, then replay the file.", H)
                node.text, repairs = hr["hire_date"], repairs + 1
        candidate = etree.tostring(root, encoding="unicode")
        if repairs and not schema_errors(candidate):
            fixed = candidate
        else:
            say("unresolved", "The correct value can't be confirmed from HR, so no fix is offered.", E)
    elif kind == "transport":
        say("fact", f"The vendor's gateway returned HTTP {run['http_status']}. The file itself passes the format check.", R)
        say("inference", "This looks like an outage on the vendor's side, not a data problem.", R, *L)
        say("recommendation", "Replay the same file once the vendor is available. The replay key stops duplicates.", R)
    elif kind == "auth":
        say("fact", f"The vendor refused the sign-in with HTTP {run['http_status']}. The log shows an expired token.", R, L[-1])
        say("recommendation", "Renew the token, then replay the same file. The data doesn't need to change.", R)
    elif kind == "rate_limit":
        wait = re.search(r"Retry-After: (\d+)", " ".join(e["message"] for e in related))
        say("fact", f"The vendor limited requests with HTTP {run['http_status']}" + (f" and asked for a {wait.group(1)}-second wait." if wait else "."), R, *L)
        say("recommendation", "Replay after the wait. If it repeats, space the runs out.", R)
    elif kind == "business":
        message = re.search(r"<faultstring>(.*?)</faultstring>", run["response"])
        say("fact", f"The request was well formed but a business rule rejected it: {message.group(1) if message else 'no message given'}", R)
        say("unresolved", "The message doesn't say which record broke the rule.", R)
        say("recommendation", "Check the dates with the data owner. A replay would fail the same way.", R)
    else:
        say("unresolved", f"The run failed with HTTP {run['http_status']}, and neither the log nor the file explains why.", R, *L)
        say("recommendation", "Ask the vendor to look up this run by its correlation ID. No automatic fix is offered.", R)

    payload = fixed or (run["payload"] if kind in RETRYABLE else None)
    before = xmlsafe.parse(run["payload"])
    lines = etree.tostring(before, encoding="unicode").splitlines()
    diff = [d for d in difflib.unified_diff(lines, (fixed or "").splitlines(), n=1, lineterm="")][2:] if fixed else []
    return {
        "run": {k: run[k] for k in ("run_id", "name", "started_at", "http_status", "correlation_id", "mapping_version", "response")},
        "kind": kind, "label": LABELS[kind], "payload": run["payload"], "highlights": highlights, "logs": related, "diff": diff,
        "answer": ctx.explainer.explain(b, draft, list(ctx.names().items())), "can_replay": payload is not None, "replay_payload": payload,
        "idempotency_key": f"{run_id}-{hashlib.sha256(payload.encode()).hexdigest()[:12]}" if payload else None,
    }


def send(ctx: Context, run_id: str, dry_run: bool, expected_key: str | None = None) -> dict:
    """The payload is rebuilt here, never taken from the browser. `expected_key` names the exact file that was approved."""
    if ctx.vendor is None:
        raise ValueError("No payroll vendor is connected. Set VENDOR_BASE_URL and VENDOR_TOKEN.")
    d = diagnose(ctx, run_id)
    if not d["can_replay"]:
        raise ValueError("This run can't be replayed.")
    if expected_key and d["idempotency_key"] != expected_key:
        raise ValueError("the file is no longer the one that was approved. Request the replay again")
    reply = ctx.vendor.post(
        "/external/payroll-vendor/imports", params={"dry_run": dry_run}, content=d["replay_payload"].encode(),
        headers={"Authorization": f"Bearer {ctx.vendor_token}", "Idempotency-Key": d["idempotency_key"], "Content-Type": "application/xml"},
    )
    return {"http_status": reply.status_code, **reply.json(), "file_key": d["idempotency_key"]}
