"""The chat: the model only picks a lookup, and the core decides what each person gets."""
import pytest
from conftest import AVERY, KIM, LENA, MORGAN, RILEY, SAM
from wdkit.llm import ModelError

from core.chat import LOOKUPS, SUGGESTIONS, Choice, hide_people


class Model:
    name = "test-model"

    def __init__(self):
        self.reply, self.sent, self.schema = {}, "", None

    def json(self, system, user, schema=None):
        self.sent, self.schema = system + "\n" + user, schema
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def model(demo):
    demo.http.app.state.chat.model = Model()
    demo.check()
    return demo.http.app.state.chat.model


def ask(demo, model, who, source, question, reply):
    model.reply = reply
    answer = demo.call(who, "POST", "/chat", {"source": source, "question": question})
    assert answer.status_code == 200, answer.text
    return answer.json()


def titles(answer):
    return [r["title"] for r in answer["rows"]]


def test_workday_questions(demo, model):
    demo.event("hire")
    got = ask(demo, model, MORGAN, "workday", "who joins next week?", {"lookup": "starting", "days": 7})
    assert got["answer"] == "1 person you can see starts in the next 7 days." and titles(got) == ["Maya Flores"]  # live, before the next check
    got = ask(demo, model, MORGAN, "workday", "tell me about tom", {"lookup": "person", "person": "P1"})
    assert {"title": "Manager", "detail": "Avery Chen"} in got["rows"]
    assert titles(ask(demo, model, MORGAN, "workday", "any contracts over?", {"lookup": "contracts", "days": 0})) == ["Priya Nair"]
    assert titles(ask(demo, model, MORGAN, "workday", "who is in Payroll", {"lookup": "people", "department": "Payroll"})) == ["Avery Chen", "Tom Becker"]
    assert titles(ask(demo, model, MORGAN, "workday", "Lena's team", {"lookup": "team", "person": "P1"})) == ["Kim Duarte", "Priya Nair"]
    demo.event("end-contract")
    assert titles(ask(demo, model, MORGAN, "workday", "who left", {"lookup": "leaving"})) == ["Priya Nair"]


def test_servicenow_questions(demo, model):
    demo.event("hire")
    demo.event("move")
    demo.check()
    assert titles(ask(demo, model, RILEY, "servicenow", "what can Tom Becker use", {"lookup": "access", "person": "P1"})) == ["Building", "Payroll system", "Staff systems"]
    assert titles(ask(demo, model, RILEY, "servicenow", "who has payroll", {"lookup": "who_has", "system": "payroll"})) == ["Avery Chen", "Tom Becker"]
    got = ask(demo, model, RILEY, "servicenow", "open tickets", {"lookup": "tickets", "state": "open"})
    assert len(got["rows"]) == 2 and "Prepare a laptop for Maya Flores" in " ".join(titles(got)) and got["rows"][0]["case"].startswith("CASE-")
    demo.sn.tasks[0]["state"] = "3"
    assert len(ask(demo, model, RILEY, "servicenow", "closed ones", {"lookup": "tickets", "state": "closed"})["rows"]) == 1
    assert ask(demo, model, RILEY, "servicenow", "tickets for Tom", {"lookup": "tickets", "person": "P1"})["rows"] == []
    demo.sn.tasks.append({"number": "SCTASK1", "state": "1", "short_description": "Someone else's", "correlation_id": "", "correlation_display": ""})
    assert "SCTASK1" not in str(ask(demo, model, RILEY, "servicenow", "all tickets", {"lookup": "tickets"}))


def test_people_get_only_what_they_may_see(demo, model):
    demo.event("hire")
    demo.check()
    unseen = ask(demo, model, AVERY, "workday", "tell me about Maya", {"lookup": "person", "person": "P1"})
    unknown = ask(demo, model, AVERY, "workday", "tell me about Bob", {"lookup": "person", "person": "Bob"})
    assert unseen == unknown and unseen["rows"] == []  # no hint that Maya exists
    assert ask(demo, model, AVERY, "servicenow", "what can Priya use", {"lookup": "access", "person": "P1"})["rows"] == []
    assert titles(ask(demo, model, LENA, "servicenow", "who has staff systems", {"lookup": "who_has", "system": "staff"})) == ["Kim Duarte", "Lena Fischer", "Priya Nair"]
    assert len(ask(demo, model, SAM, "servicenow", "tickets", {"lookup": "tickets"})["rows"]) == 2
    assert ask(demo, model, LENA, "servicenow", "tickets", {"lookup": "tickets"})["rows"] == []
    assert demo.call(KIM, "POST", "/chat", {"source": "workday", "suggestion": 0}).status_code == 403


@pytest.mark.parametrize("reply", [
    {"lookup": "drop_table"}, {"lookup": "access", "person": "P1"}, {"lookup": "starting", "days": 9999}, {"lookup": "people", "sql": "1=1"}, {"answer": "Tom earns 100,000"}, [], {"lookup": "unclear"},
])
def test_a_bad_choice_runs_nothing(demo, model, reply):
    got = ask(demo, model, MORGAN, "workday", "tell me about Tom", reply)
    assert got["rows"] == [] and got["answer"].startswith("I'm not sure") and got["lookup"] is None


def test_the_chat_cannot_change_anything(demo, model):
    before = len(demo.sn.tasks)
    got = ask(demo, model, MORGAN, "servicenow", "close Priya's account", {"lookup": "change"})
    assert "can't change anything" in got["answer"] and len(demo.sn.tasks) == before
    assert all(method == "GET" for method, url, _ in demo.to_servicenow.sent)


def test_the_model_sees_no_names_or_records(demo, model):
    ask(demo, model, MORGAN, "workday", "Does Tom Becker or 30007 report to avery?", {"lookup": "unclear"})
    assert "Question: Does P1 or P2 report to P3?" in model.sent
    assert not any(n in model.sent for n in ("Becker", "Tom", "Chen", "30006", "30007", "Accountant"))
    assert model.schema["properties"]["person"]["enum"] == ["P1", "P2", "P3"]


def test_names():
    people = {"1": {"name": "Will Stone"}, "2": {"name": "Ana Stone"}, "3": {"name": "May Lee"}}
    assert hide_people("When will May start?", people, set(people))[:2] == ("When will P1 start?", {"P1": "3"})
    assert hide_people("Will Stone's team", people, set(people))[0] == "P1's team"
    assert hide_people("the Stone record", people, {"1", "2"})[2] == "Stone"
    assert hide_people("the Stone record", people, {"2"})[1:] == ({"P1": "2"}, None)
    assert hide_people("the Stone record", people, {"3"})[2] is None
    assert hide_people("anyone", {}, set()) == ("anyone", {}, None)


def test_when_the_model_is_missing_or_down(demo, model):
    model.reply = ModelError("no")
    assert "didn't answer" in demo.call(MORGAN, "POST", "/chat", {"source": "workday", "question": "hi"}).json()["answer"]
    demo.http.app.state.chat.model = None
    assert demo.call(MORGAN, "POST", "/chat", {"source": "workday", "question": "hi"}).status_code == 409
    for source, items in SUGGESTIONS.items():
        for n, (_, lookup, args) in enumerate(items):
            Choice(lookup=lookup, **args)
            got = demo.call(MORGAN, "POST", "/chat", {"source": source, "suggestion": n})
            assert got.status_code == 200 and got.json()["lookup"]
    assert demo.call(MORGAN, "POST", "/chat", {"source": "workday", "suggestion": 9}).status_code == 404
    assert demo.call(MORGAN, "POST", "/chat", {"source": "payroll", "suggestion": 0}).status_code == 422


def test_the_log_keeps_the_lookup_but_not_the_question(demo, model):
    ask(demo, model, MORGAN, "workday", "tell me about Tom, my secret friend", {"lookup": "person", "person": "P1"})
    entry = demo.call(MORGAN, "GET", "/log").json()["entries"][0]
    assert entry["action"] == "chat.ask" and "30006" in entry["detail"] and "secret" not in entry["detail"]


def test_a_person_the_model_left_out_is_put_back(demo, model):
    demo.event("hire")
    demo.check()
    assert ask(demo, model, MORGAN, "servicenow", "anything outstanding for Tom?", {"lookup": "tickets"})["rows"] == []
    assert len(ask(demo, model, MORGAN, "servicenow", "anything outstanding for Maya?", {"lookup": "tickets"})["rows"]) == 2


def test_the_gateway_lists_only_known_groups(demo):
    assert demo.engine.gateway.members("payroll") == ["30002", "30006"]
    assert demo.to_gateway.request("GET", "/groups/admin/members", headers=demo.engine.gateway.headers).status_code == 404
    assert demo.to_gateway.request("GET", "/requests").status_code == 401
    assert set(LOOKUPS) == set(SUGGESTIONS)
