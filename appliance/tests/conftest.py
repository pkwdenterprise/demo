import os

os.environ["WDKIT_DB_KEY"] = "test-key"
for name in ("WDKIT_LLM_BASE_URL", "WDKIT_LLM_MODEL", "CHECK_SECONDS", "APPLIANCE_CONFIG"):
    os.environ.pop(name, None)

from dataclasses import dataclass  # noqa: E402
from datetime import date, timedelta  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
import yaml  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from wdkit.privacy import FieldPolicy  # noqa: E402
from wdkit.store import Store  # noqa: E402
from wdkit.workday import Settings as WorkdaySettings  # noqa: E402

from core.api import create_app as create_core  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.gateway_client import Gateway  # noqa: E402
from gateway.api import create_app as create_gateway  # noqa: E402
from gateway.settings import CONFIG, Settings  # noqa: E402
from standins import events  # noqa: E402
from standins.company import READER, TENANT  # noqa: E402
from standins.servicenow import LOGIN  # noqa: E402
from standins.servicenow import create_app as create_servicenow  # noqa: E402
from standins.workday import Tenant  # noqa: E402
from standins.workday import create_app as create_workday  # noqa: E402

MORGAN, AVERY, SAM, LENA, RILEY, KIM = "30001", "30002", "30003", "30004", "30005", "30008"
TOKEN = "core-token"


class Clock:
    def __init__(self):
        self.day = date(2026, 12, 23)  # a Wednesday

    def __call__(self):
        return self.day

    def forward(self, days):
        self.day += timedelta(days=days)


class Wire:
    """Passes calls to a test app and keeps what was sent. Can be unplugged."""

    def __init__(self, client):
        self.client, self.sent, self.down = client, [], False

    def request(self, method, url, **kwargs):
        if self.down:
            raise httpx.ConnectError("unplugged")
        self.sent.append((method, url, kwargs))
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        return self.client.request(method, url, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)


@dataclass
class Demo:
    clock: Clock
    tenant: Tenant
    sn: object
    to_workday: Wire
    to_servicenow: Wire
    to_gateway: Wire
    engine: Engine
    http: TestClient
    workday: TestClient

    def event(self, name):
        reply = self.workday.post(f"/ccx/service/{TENANT}/Staffing/v47.1", content=events.message(name, self.clock()))
        assert reply.status_code == 200, reply.text

    def call(self, who, method, path, body=None):
        return self.http.request(method, "/api" + path, json=body, headers={"X-Demo-User": who} if who else {})

    def check(self):
        reply = self.call(MORGAN, "POST", "/check")
        assert reply.status_code == 200, reply.text
        return reply.json()

    def case(self, who, name):
        """The full case for this person, or None if they can't see it."""
        found = next((c for c in self.call(who, "GET", "/cases").json() if c["worker"]["name"].startswith(name)), None)
        return found and self.call(who, "GET", f"/cases/{found['id']}").json()

    def decide(self, who, name, template, group=None, approve=True):
        step = self.step(MORGAN, name, template, group)
        return self.call(who, "POST", f"/approvals/{step['approval_id']}", {"approve": approve})

    def step(self, who, name, template, group=None):
        return next(s for s in self.case(who, name)["steps"] if (s["template"], s["grp"]) == (template, group))

    def close(self, ticket, work=True):
        assert self.sn.close(ticket, work)


@pytest.fixture
def demo():
    clock = Clock()
    tenant = Tenant(clock)
    workday, servicenow = TestClient(create_workday(tenant)), TestClient(create_servicenow())
    servicenow.auth = LOGIN
    to_workday, to_servicenow = Wire(workday), Wire(servicenow)
    settings = Settings(WorkdaySettings("http://workday", TENANT, *READER, READER[0]), "http://servicenow", *LOGIN, TOKEN,
                        FieldPolicy.load(CONFIG / "fields.yaml", TOKEN), yaml.safe_load((CONFIG / "requests.yaml").read_text()))
    to_gateway = Wire(TestClient(create_gateway(settings, to_workday, to_servicenow, clock)))
    engine = Engine(Store(":memory:", "k"), Gateway(to_gateway, TOKEN), yaml.safe_load((CONFIG / "access.yaml").read_text()), clock)
    with TestClient(create_core(engine, reach=lambda host, port: False), base_url="http://localhost") as http:
        yield Demo(clock, tenant, servicenow.app.state.instance, to_workday, to_servicenow, to_gateway, engine, http, workday)
