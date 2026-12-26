import os
import tempfile

os.environ["WDKIT_DB_KEY"] = "test-key"
os.environ["VENDOR_TOKEN"] = "vendor-demo-token"
os.environ["WDKIT_DATA"] = tempfile.mkdtemp()
for name in ("WDKIT_LLM_BASE_URL", "WDKIT_LLM_MODEL", "WDKIT_AUTH", "VENDOR_BASE_URL"):
    os.environ.pop(name, None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from mock_workday.server import create_app as create_mock  # noqa: E402
from portfolio.api import create_app  # noqa: E402
from portfolio.context import build  # noqa: E402

PAYROLL, ANALYST, HRIS, MANAGER, EMPLOYEE, APPROVER = "21002", "21003", "21004", "21005", "21006", "21001"


class FakeModel:
    """Returns canned replies, or raises, and remembers what it was sent."""

    name = "fake-model"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def json(self, system, user):
        self.sent.append(system + user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def ctx():
    mock = TestClient(create_mock())
    return build(mock, ":memory:", vendor=mock)


@pytest.fixture
def api(ctx):
    with TestClient(create_app(ctx), base_url="http://localhost") as client:
        def call(user, method, path, body=None):
            return client.request(method, "/api" + path, json=body, headers={"X-Demo-User": user} if user else {})
        yield call
