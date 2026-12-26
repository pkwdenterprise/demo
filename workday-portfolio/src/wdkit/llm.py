"""One small client for any OpenAI-compatible chat endpoint: Ollama, a LiteLLM proxy, vLLM or a hosted API.

With no endpoint configured there is no model, and every app uses its rules engine.
"""
import json
import os

import httpx


class ModelError(Exception):
    pass


class ChatModel:
    def __init__(self, base_url: str, model: str, api_key: str = "", http: httpx.Client | None = None):
        self.name = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = http or httpx.Client(timeout=60)

    @classmethod
    def from_env(cls) -> "ChatModel | None":
        url, model = os.environ.get("WDKIT_LLM_BASE_URL"), os.environ.get("WDKIT_LLM_MODEL")
        return cls(url, model, os.environ.get("WDKIT_LLM_API_KEY", "")) if url and model else None

    def json(self, system: str, user: str, schema: dict | None = None) -> dict:
        """With a schema, endpoints that support structured output can only reply in that shape. Check the reply anyway."""
        body = {"model": self.name, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if schema:
            body |= {"temperature": 0, "reasoning_effort": "none", "response_format": {"type": "json_schema", "json_schema": {"name": "reply", "strict": True, "schema": schema}}}
        try:
            reply = self._http.post(self._url, json=body, headers=self._headers)
            reply.raise_for_status()
            text = reply.json()["choices"][0]["message"]["content"]
            start, end = text.index("{"), text.rindex("}") + 1
            return json.loads(text[start:end])
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            raise ModelError(str(exc)) from exc
