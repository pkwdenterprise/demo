"""Checks the mock against Workday's own published contract, when it has been downloaded."""
import hashlib
import json

import pytest
from lxml import etree

from mock_workday.server import get_workers_response
from wdkit import xmlsafe
from wdkit.contracts import describe, diff
from wdkit.paths import CONTRACTS, FIXTURES
from wdkit.workday import VERSION, WD, get_workers_request

OFFICIAL = CONTRACTS / "official"
XSD = OFFICIAL / f"Human_Resources_{VERSION}.xsd"
needs_contract = pytest.mark.skipif(not XSD.exists(), reason="run `wdkit contracts-fetch` first")


@pytest.fixture(scope="module")
def schema():
    return xmlsafe.load_schema(XSD)


def reparsed(node):
    return etree.fromstring(etree.tostring(node))


@needs_contract
def test_downloaded_files_match_the_recorded_source():
    for entry in json.loads((CONTRACTS / "provenance.json").read_text()):
        path = OFFICIAL / entry["file"]
        if path.exists():
            assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], entry["file"]


@needs_contract
def test_requests_and_responses_are_valid(schema):
    workers = json.loads((FIXTURES / "workers.json").read_text())
    schema.assertValid(reparsed(get_workers_request(1, 50)))
    for page in (1, 2, 3):
        schema.assertValid(reparsed(get_workers_response(workers, page, 50)))


@needs_contract
def test_the_schema_check_can_fail(schema):
    bad = get_workers_request(1, 50)
    etree.SubElement(bad, f"{{{WD}}}Not_A_Real_Element")
    assert not schema.validate(reparsed(bad))


def xsd(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(f'<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">{body}</xs:schema>')
    return describe(path)


def test_required_field_in_a_new_type_is_not_breaking(tmp_path):
    kind = '<xs:complexType name="{0}"><xs:sequence>{1}</xs:sequence></xs:complexType>'
    a = '<xs:element name="A" type="xs:string"/>'
    old = xsd(tmp_path, "1.xsd", kind.format("Used", a))
    new = xsd(tmp_path, "2.xsd", kind.format("Used", a + '<xs:element name="B" type="xs:string"/>') + kind.format("Brand_New", a))
    assert {c.path: c.breaking for c in diff(old, new)} == {"Used/B": True, "Brand_New/A": False}
