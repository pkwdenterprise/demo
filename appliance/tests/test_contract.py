"""The messages, checked against Workday's published schemas. Skipped until those are downloaded, in ../workday-portfolio:

    uv run wdkit contracts-fetch
    uv run wdkit contracts-fetch --service Staffing
"""
from datetime import timedelta

import pytest
from conftest import Clock
from lxml import etree
from wdkit import xmlsafe
from wdkit.workday import NS

from gateway.settings import CONFIG
from gateway.workday import request as get_workers
from standins import events
from standins.workday import Tenant

DOWNLOADS = CONFIG.parents[1] / "workday-portfolio" / "contracts" / "official"


@pytest.fixture(scope="module", params=["Human_Resources", "Staffing"])
def schema(request):
    path = DOWNLOADS / f"{request.param}_v47.1.xsd"
    if not path.exists():
        pytest.skip(f"{path.name} isn't downloaded")
    return request.param, xmlsafe.load_schema(path)


def valid(schema, node):
    # Parsed again so that it is checked exactly as it would travel.
    fresh = xmlsafe.parse(etree.tostring(node))
    assert schema.validate(fresh), schema.error_log


def test_messages_follow_the_published_contract(schema):
    service, xsd = schema
    clock = Clock()
    t = Tenant(clock)
    asks = [get_workers(clock(), 1, 100), get_workers(clock(), 1, 1, "30006"), get_workers(clock(), 1, 1, "C4001", "Contingent_Worker_ID")]
    if service == "Staffing":
        for name, handle in (("hire", t.hire), ("move", t.change_job), ("end-contract", t.end_contract)):
            body = xmlsafe.parse(events.message(name, clock())).find("env:Body", NS)[0]
            valid(xsd, body)
            valid(xsd, handle(body))
    for ask in asks:
        valid(xsd, ask)
        valid(xsd, t.get_workers(ask))
    valid(xsd, t.get_workers(get_workers(clock() + timedelta(days=30), 1, 100)))
