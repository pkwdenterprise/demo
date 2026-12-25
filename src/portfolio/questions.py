"""Finding people in a typed question."""
import re

from .context import Context


def find_workers(ctx: Context, text: str) -> list[dict]:
    """Workers named by ID or full name. Shared names return every match so the caller has to ask."""
    ids = set(re.findall(r"\b\d{5}\b", text))
    words = " " + re.sub(r"[^a-z ]+", " ", re.sub(r"['’]s\b", "", text.lower())) + " "
    rows = ctx.store.query("SELECT worker_id, name, title, department, location FROM worker ORDER BY worker_id")
    if by_id := [r for r in rows if r["worker_id"] in ids]:
        return by_id
    return [r for r in rows if f" {re.sub(r'[^a-z ]+', ' ', r['name'].lower())} " in re.sub(r" +", " ", words)]
