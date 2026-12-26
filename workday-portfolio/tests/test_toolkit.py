import pytest
import sqlcipher3.dbapi2 as sqlcipher
from conftest import FakeModel

from wdkit import xmlsafe
from wdkit.audit import Audit
from wdkit.explain import Bundle, Explainer, Statement, verify
from wdkit.llm import ModelError
from wdkit.money import cents, fmt
from wdkit.privacy import FieldPolicy, Pseudonymizer, redact, reidentification_risk
from wdkit.store import Store


def test_money():
    assert cents("$1,234.565") == 123457
    assert cents("-0.05") == -5
    assert fmt(-123456) == "-$1,234.56"
    assert fmt(5, signed=True) == "+$0.05"


def test_store_is_encrypted_and_needs_the_right_key(tmp_path):
    path = tmp_path / "a.db"
    store = Store(path, "it's a key")
    store.replace_table("t", [{"x": "FINDME"}])
    assert store.query("SELECT x FROM t") == [{"x": "FINDME"}]
    raw = path.read_bytes()
    assert b"FINDME" not in raw and not raw.startswith(b"SQLite format 3")
    with pytest.raises(sqlcipher.DatabaseError):
        Store(path, "wrong")


def test_failed_transaction_rolls_back():
    store = Store(":memory:", "k")
    store.execute("CREATE TABLE t (x)")
    with pytest.raises(RuntimeError), store.transaction():
        store.execute("INSERT INTO t VALUES (1)")
        raise RuntimeError
    assert store.query("SELECT * FROM t") == []


def test_unlisted_fields_are_dropped_at_the_boundary():
    policy = FieldPolicy({"datasets": {"d": {"id": "keep", "bank": "mask", "who": "hash", "ssn": "drop"}}}, "s")
    rows, summary = policy.apply("d", [{"id": 1, "bank": "00123456789", "who": "x", "ssn": "900-11-2222", "surprise": "y"}])
    assert rows[0]["id"] == 1 and rows[0]["bank"] == "•••••••6789" and rows[0]["who"] != "x"
    assert set(rows[0]) == {"id", "bank", "who"}
    assert summary["dropped"] == {"ssn": 1, "surprise": 1}


def test_loaded_data_has_no_sensitive_fields(ctx):
    columns = set(ctx.store.query("SELECT * FROM pay_result LIMIT 1")[0])
    assert "national_id" not in columns
    assert all(r["bank_account"].startswith("•") for r in ctx.store.query("SELECT bank_account FROM pay_result"))
    text = str(ctx.store.query("SELECT * FROM integration_run"))
    assert "eyJhbGciOi" not in text and "sk-demo" not in text and "[REDACTED]" in text


@pytest.mark.parametrize("secret", ["Bearer abcdef123456", "password=hunter22", '"api_key": "zzz999"', "<wsse:Password>pw12345</wsse:Password>", "900-12-3456", "a.b@example.com"])
def test_redact(secret):
    hidden = redact(f"x {secret} y")
    assert not any(part in hidden for part in ("abcdef123456", "hunter22", "zzz999", "pw12345", "900-12-3456", "a.b@"))


def test_pseudonyms_round_trip():
    p = Pseudonymizer([("21013", "Jordan Ellis"), ("21025", "Jordan Lee")])
    hidden = p.hide("Jordan Ellis (21013) and Jordan Lee")
    assert "Jordan" not in hidden and "21013" not in hidden
    assert p.reveal(hidden) == "Jordan Ellis (21013) and Jordan Lee"


def test_k_anonymity():
    r = reidentification_risk([{"a": 1}] * 5 + [{"a": 2}], ["a"])
    assert (r["k"], r["unique"], r["below_threshold"]) == (1, 1, 1)


def test_audit_detects_edits_and_deletions():
    store = Store(":memory:", "k")
    audit = Audit(store)
    for n in range(3):
        audit.record("u", f"a{n}", "ok", token="token=abc12345")
    assert audit.verify() == {"ok": True, "entries": 3}
    assert "abc12345" not in audit.recent()[0]["detail"]
    store.execute("UPDATE audit SET outcome='no' WHERE seq=2")
    assert audit.verify()["broken_at"] == 2
    store.execute("UPDATE audit SET outcome='ok' WHERE seq=2")
    store.execute("DELETE FROM audit WHERE seq=1")
    assert not audit.verify()["ok"]


@pytest.mark.parametrize("payload", [
    '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>',
    '<!DOCTYPE a [<!ENTITY x "ha"><!ENTITY y "&x;&x;">]><a>&y;</a>',
])
def test_xml_entities_are_refused(payload):
    with pytest.raises(xmlsafe.UnsafeXML):
        xmlsafe.parse(payload)


# ---- grounding ----
def bundle():
    b = Bundle()
    b.add("A", "s", "Net pay", change="$800.00")
    b.add("B", "s", "Gap", amount="$5.00")
    return b


DRAFT = [Statement("fact", "Net pay fell by $800.00.", ("A",)), Statement("unresolved", "$5.00 is unexplained.", ("B",))]


def test_verify_rejects_ungrounded_statements():
    kept, rejected = verify([
        Statement("fact", "Fell by $800.00.", ("A",)), Statement("fact", "Fell by $900.00.", ("A",)),
        Statement("fact", "Fell.", ("Z",)), Statement("fact", "Fell.", ()), Statement("guess", "Fell.", ("A",)),
    ], bundle())
    assert len(kept) == 1 and len(rejected) == 4


def test_good_model_answer_is_used_and_names_never_leave():
    model = FakeModel({"statements": [{"kind": "fact", "text": "PERSON_01 lost $800.00.", "cites": ["E1"]}, {"kind": "unresolved", "text": "$5.00 is open.", "cites": ["E2"]}]})
    b = bundle()
    b.items["A"]["data"]["who"] = "Jordan Ellis"
    out = Explainer(model).explain(b, DRAFT, [("21013", "Jordan Ellis")])
    assert out["engine"] == "fake-model"
    assert out["statements"][0]["text"] == "Jordan Ellis lost $800.00."
    assert "Jordan" not in model.sent[0]


@pytest.mark.parametrize("reply", [
    {"statements": [{"kind": "fact", "text": "It was a tax change of $42.", "cites": ["E1"]}]},
    {"statements": [{"kind": "fact", "text": "Fell by $800.00.", "cites": ["E1"]}]},  # hides the unresolved amount
    {"oops": 1}, ["not", "a", "dict"], ModelError("down"),
])
def test_bad_model_answers_fall_back_to_the_rules(reply):
    out = Explainer(FakeModel(reply)).explain(bundle(), DRAFT)
    assert out["engine"] == "rules" and len(out["statements"]) == 2 and out["note"]


def test_chat_client_speaks_the_openai_format_and_reports_errors():
    import httpx

    from wdkit.llm import ChatModel

    def server(request):
        assert request.url.path == "/v1/chat/completions" and request.headers["authorization"] == "Bearer k"
        return httpx.Response(200, json={"choices": [{"message": {"content": 'Sure:\n```json\n{"a": 1}\n```'}}]})

    good = ChatModel("http://x/v1", "m", "k", httpx.Client(transport=httpx.MockTransport(server)))
    assert good.json("s", "u") == {"a": 1}
    bad = ChatModel("http://x/v1", "m", http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    with pytest.raises(ModelError):
        bad.json("s", "u")
