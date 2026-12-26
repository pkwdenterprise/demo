"""Privacy boundary: field policy on the way in, redaction in logs, pseudonyms on the way to a model."""
import hashlib
import hmac
import json
import re
from collections import Counter
from collections.abc import Iterable

import yaml

_REDACTIONS = [
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{6,}"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)((?:password|passwd|secret|token|api[_-]?key)\"?\s*[=:]\s*\"?)(?!\[REDACTED)[^\s\",;&<]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(<(?:\w+:)?password[^>]*>)[^<]*"), r"\1[REDACTED]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[NATIONAL_ID]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]*\w"), "[EMAIL]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class FieldPolicy:
    """Allow-list per dataset. A field the policy does not name is dropped, never passed through."""

    def __init__(self, config: dict, secret: str):
        self.datasets = config["datasets"]
        self._secret = secret.encode()

    @classmethod
    def load(cls, path, secret: str) -> "FieldPolicy":
        return cls(yaml.safe_load(path.read_text()), secret)

    def _transform(self, action: str, value):
        if value is None or action == "keep":
            return value
        if action == "hash":
            return hmac.new(self._secret, str(value).encode(), hashlib.sha256).hexdigest()[:16]
        if action == "mask":
            return "•" * max(len(str(value)) - 4, 0) + str(value)[-4:]
        if action == "redact_text":
            return json.loads(redact(json.dumps(value))) if isinstance(value, (dict, list)) else redact(str(value))
        raise ValueError(f"unknown privacy action: {action}")

    def apply(self, dataset: str, rows: Iterable[dict]) -> tuple[list[dict], dict]:
        rules = self.datasets[dataset]
        dropped: Counter = Counter()
        out = []
        for row in rows:
            dropped.update(k for k in row if rules.get(k, "drop") == "drop")
            out.append({k: self._transform(a, row.get(k)) for k, a in rules.items() if a != "drop"})
        return out, {
            "dataset": dataset,
            "rows": len(out),
            "kept": [k for k, a in rules.items() if a == "keep"],
            "transformed": {k: a for k, a in rules.items() if a not in ("keep", "drop")},
            "dropped": dict(dropped),
        }


class Pseudonymizer:
    """Swaps known people for stable tokens before text leaves the process, and swaps them back after."""

    def __init__(self, people: Iterable[tuple[str, str]]):
        self._forward: dict[str, str] = {}
        for n, (worker_id, name) in enumerate(sorted(set(people)), 1):
            self._forward[name] = f"PERSON_{n:02d}"
            self._forward[worker_id] = f"WID_{n:02d}"
        self._back = {v: k for k, v in self._forward.items()}
        keys = sorted(self._forward, key=len, reverse=True)
        self._pattern = re.compile("|".join(rf"(?<!\w){re.escape(k)}(?!\w)" for k in keys)) if keys else None

    def hide(self, text: str) -> str:
        text = self._pattern.sub(lambda m: self._forward[m.group()], text) if self._pattern else text
        return redact(text)

    def reveal(self, text: str) -> str:
        return re.sub(r"\b(?:PERSON|WID)_\d+\b", lambda m: self._back.get(m.group(), m.group()), text)


def reidentification_risk(rows: list[dict], quasi_identifiers: list[str], k: int = 5) -> dict:
    """k-anonymity: how many people share each combination of quasi-identifiers."""
    groups = Counter(tuple(r[q] for q in quasi_identifiers) for r in rows)
    exposed = sum(n for n in groups.values() if n < k)
    return {
        "quasi_identifiers": quasi_identifiers,
        "records": len(rows),
        "groups": len(groups),
        "k": min(groups.values(), default=0),
        "threshold": k,
        "unique": sum(1 for n in groups.values() if n == 1),
        "below_threshold": exposed,
        "share_below_threshold": round(exposed / len(rows), 4) if rows else 0,
    }
