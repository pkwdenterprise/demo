"""Wires the toolkit together and loads one snapshot of data through the privacy boundary."""
import csv
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx
import yaml

from wdkit.approvals import Approvals
from wdkit.audit import Audit
from wdkit.authz import AccessPolicy, visible_workers
from wdkit.explain import Explainer
from wdkit.llm import ChatModel
from wdkit.paths import CONFIG, DATA, FIXTURES
from wdkit.privacy import FieldPolicy
from wdkit.store import Store, load_key
from wdkit.workday import Settings, WorkdayClient

# The demo company is frozen at this moment so every story gives the same answer each time.
NOW = datetime(2026, 12, 21, 9, 0)


@dataclass
class Context:
    store: Store
    audit: Audit
    policy: AccessPolicy
    approvals: Approvals
    explainer: Explainer
    model: ChatModel | None
    vendor: httpx.Client | None  # never the Workday connection
    vendor_token: str
    config: dict = field(default_factory=dict)
    boundary: list[dict] = field(default_factory=list)
    client: WorkdayClient | None = None
    privacy: FieldPolicy | None = None

    def scope(self, who) -> set[str]:
        return visible_workers(self.store, self.policy, who)

    def reset(self) -> None:
        """Start the demo again. Requests leave the queue but are kept, and so is the audit trail."""
        self.load()
        self.approvals.archive()

    def load(self) -> None:
        """Reload the data snapshot."""
        boundary = []
        sources = {
            "worker": ("Workday SOAP, Get_Workers", self.client.workers),
            "worker_event": ("Simulated report", lambda: self.client.report("worker_events")),
            "pay_result": ("Simulated report", lambda: self.client.report("pay_results")),
            "bp_definition": ("Simulated report", lambda: self.client.report("bp_definitions")),
            "bp_instance": ("Simulated report", lambda: self.client.report("bp_instances")),
            "security_config": ("Simulated report", lambda: self.client.report("security_config")),
            "integration_run": ("Simulated report", lambda: self.client.report("integration_runs")),
            "payroll_vendor": ("Vendor file (CSV)", lambda: _csv(FIXTURES / "payroll_vendor.csv")),
            "benefits_vendor": ("Vendor file (CSV)", lambda: _csv(FIXTURES / "benefits_vendor.csv")),
        }
        for dataset, (source, load) in sources.items():
            rows, summary = self.privacy.apply(dataset, load())
            self.store.replace_table(dataset, [{k.lower(): v for k, v in r.items()} for r in rows])
            boundary.append({**summary, "source": source})
        self.audit.record("system", "data.load", "ok", datasets={b["dataset"]: b["rows"] for b in boundary})
        self.boundary = boundary

    def names(self) -> dict[str, str]:
        return {r["worker_id"]: r["name"] for r in self.store.query("SELECT worker_id, name FROM worker")}


def _csv(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def vendor_client() -> httpx.Client | None:
    """The payroll vendor has its own address and token. With no address, nothing can be sent."""
    url = os.environ.get("VENDOR_BASE_URL")
    if url and not os.environ.get("VENDOR_TOKEN"):
        raise RuntimeError("VENDOR_BASE_URL also needs VENDOR_TOKEN.")
    return httpx.Client(base_url=url, timeout=30) if url else None


def build(http: httpx.Client | None = None, db_path: str | Path | None = None, model: ChatModel | None = None, vendor: httpx.Client | None = None) -> Context:
    settings = Settings.from_env()
    key = load_key(DATA)
    if db_path is None:
        DATA.mkdir(parents=True, exist_ok=True)
        db_path = DATA / "portfolio.db"
    store = Store(db_path, key)
    policy = AccessPolicy.load(CONFIG / "access.yaml")
    audit = Audit(store)
    client = WorkdayClient(settings, http)
    ctx = Context(
        store, audit, policy, Approvals(store, audit, policy), Explainer(model), model, vendor or vendor_client(),
        os.environ.get("VENDOR_TOKEN", ""),
        {n: yaml.safe_load((CONFIG / f"{n}.yaml").read_text()) for n in ("mappings", "report_catalog", "tasks")},
    )
    ctx.client, ctx.privacy = client, FieldPolicy.load(CONFIG / "privacy.yaml", key)
    ctx.load()
    return ctx
