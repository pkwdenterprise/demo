import io
import json

import pytest

from wdkit import cli
from wdkit.paths import CONTRACTS, FIXTURES


def run(capsys, *args):
    cli.main(list(args))
    return json.loads(capsys.readouterr().out)


def test_contracts_diff(capsys):
    v = CONTRACTS / "simulated"
    r = run(capsys, "contracts-diff", str(v / "worker_export_v1.xsd"), str(v / "worker_export_v2.xsd"))
    assert (r["breaking"], r["additive"]) == (2, 1)


def test_risk(capsys):
    r = run(capsys, "risk", str(FIXTURES / "payroll_vendor.csv"), "--fields", "HIRE_DT")
    assert r["records"] == 129 and r["k"] == 1
    with pytest.raises(SystemExit):
        cli.main(["risk", str(FIXTURES / "payroll_vendor.csv"), "--fields", "NOPE"])


def test_redact(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("password=hunter22"))
    cli.main(["redact"])
    assert "hunter22" not in capsys.readouterr().out


def test_extract_refuses_datasets_without_a_policy():
    with pytest.raises(SystemExit, match="no entry"):
        cli.main(["extract", "mystery"])
