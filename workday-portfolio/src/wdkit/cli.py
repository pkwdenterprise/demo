"""wdkit: the toolkit from a terminal. Results are JSON unless noted."""
import argparse
import csv
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .audit import Audit
from .contracts import describe, diff
from .paths import CONFIG, CONTRACTS, DATA
from .privacy import FieldPolicy, redact, reidentification_risk
from .store import Store, load_key
from .workday import VERSION, IncompleteData, Settings, WorkdayClient, WorkdayFault

CONTRACT_URL = "https://community.workday.com/sites/default/files/file-hosting/productionapi/{service}/{version}/{service}.{ext}"


def extract(a):
    key = load_key(DATA)
    policy = FieldPolicy.load(Path(a.policy), key)
    if a.dataset not in policy.datasets:
        sys.exit(f"{a.dataset} has no entry in {a.policy}. Add one before extracting it.")
    client = WorkdayClient(Settings.from_env())
    try:
        raw = client.report(a.report) if a.report else client.workers()
    except (IncompleteData, WorkdayFault) as exc:
        sys.exit(str(exc))
    rows, summary = policy.apply(a.dataset, raw)
    DATA.mkdir(parents=True, exist_ok=True)
    Store(DATA / "extract.db", key).replace_table(a.dataset, rows)
    return {**summary, "saved_to": str(DATA / "extract.db"), "encrypted": True}


def risk(a):
    with open(a.csv, newline="") as f:
        rows = list(csv.DictReader(f))
    fields = a.fields.split(",")
    if not rows or set(fields) - set(rows[0]):
        sys.exit("The file is empty or doesn't have those columns.")
    return reidentification_risk(rows, fields, a.k)


def contracts_diff(a):
    changes = [c.dict() for c in diff(describe(Path(a.old)), describe(Path(a.new)))]
    return {"breaking": sum(c["breaking"] for c in changes), "additive": sum(not c["breaking"] for c in changes), "changes": changes}


def contracts_fetch(a):
    """Download the public contract and record where it came from. The files stay out of git."""
    folder = CONTRACTS / "official"
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for ext in ("wsdl", "xsd"):
        url = CONTRACT_URL.format(service=a.service, version=a.version, ext=ext)
        reply = httpx.get(url, follow_redirects=True, timeout=120)
        reply.raise_for_status()
        name = f"{a.service}_{a.version}.{ext}"
        (folder / name).write_bytes(reply.content)
        out.append({"file": name, "url": url, "sha256": hashlib.sha256(reply.content).hexdigest(), "fetched": datetime.now(UTC).date().isoformat()})
    return out


def audit_verify(a):
    if not Path(a.db).exists():
        sys.exit(f"{a.db} doesn't exist.")
    result = Audit(Store(a.db, load_key(DATA))).verify()
    if not result["ok"]:
        print(json.dumps(result, indent=2))
        sys.exit(1)
    return result


def main(argv=None):
    p = argparse.ArgumentParser(prog="wdkit", description="Privacy-first tools for Workday data.")
    sub = p.add_subparsers(required=True, metavar="command")

    def command(name, func, help):
        c = sub.add_parser(name, help=help)
        c.set_defaults(func=func)
        return c

    c = command("extract", extract, "pull workers or a report through the privacy policy into an encrypted file")
    c.add_argument("dataset", help="a dataset named in the privacy policy, such as worker")
    c.add_argument("--report", help="custom report name; leave out to call Get_Workers")
    c.add_argument("--policy", default=str(CONFIG / "privacy.yaml"))
    c = command("risk", risk, "measure how easily people in a CSV file could be re-identified")
    c.add_argument("csv")
    c.add_argument("--fields", required=True, help="comma-separated columns someone might already know")
    c.add_argument("-k", type=int, default=5)
    command("redact", lambda a: redact(sys.stdin.read()), "remove secrets and personal identifiers from text on stdin")
    c = command("contracts-diff", contracts_diff, "compare two WSDL or XSD files and flag breaking changes")
    c.add_argument("old")
    c.add_argument("new")
    c = command("contracts-fetch", contracts_fetch, "download a public Workday SOAP contract")
    c.add_argument("--service", default="Human_Resources")
    c.add_argument("--version", default=VERSION)
    c = command("audit-verify", audit_verify, "check that an audit trail hasn't been altered")
    c.add_argument("--db", default=str(DATA / "portfolio.db"))

    a = p.parse_args(argv)
    result = a.func(a)
    print(result if isinstance(result, str) else json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
