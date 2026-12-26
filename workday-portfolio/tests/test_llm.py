

def test_a_schema_is_sent_only_when_asked_for():
    import json

    import httpx

    from wdkit.llm import ChatModel

    sent = []

    def reply(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"a": 1}'}}]})

    model = ChatModel("http://model/v1", "m", http=httpx.Client(transport=httpx.MockTransport(reply)))
    assert model.json("s", "u") == model.json("s", "u", {"type": "object"}) == {"a": 1}
    assert set(sent[0]) == {"model", "messages"} and sent[1]["response_format"]["json_schema"]["schema"] == {"type": "object"}
