"""The ground rules, tested live from inside the core."""
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait as wait_for

import httpx

from .engine import Engine

OUTSIDE = [("1.1.1.1", 443), ("example.com", 443)]
LOGINS = ("WORKDAY_USERNAME", "WORKDAY_PASSWORD", "SERVICENOW_USERNAME", "SERVICENOW_PASSWORD")


def reachable(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), timeout=2).close()
        return True
    except OSError:
        return False


def run(engine: Engine, fields: set[str], reach=reachable) -> list[dict]:
    out = []

    def add(title: str, ok: bool, detail: str):
        out.append({"title": title, "ok": ok, "detail": detail})

    outside = OUTSIDE + [(engine.meta("connections", {}).get(k), 443) for k in ("workday", "servicenow")]
    # A name lookup with no way out can hang for longer than the connection's own limit, so stop waiting after a while.
    pool = ThreadPoolExecutor()
    tries = {pool.submit(reach, h, p): h for h, p in outside if h}
    open_to = [tries[t] for t in wait_for(tries, timeout=4).done if t.result()]
    pool.shutdown(wait=False)
    add("The core can't reach the internet, Workday or ServiceNow", not open_to, f"It reached {', '.join(open_to)}." if open_to else f"Tried {', '.join(h for h, _ in outside if h)}. None answered.")
    held = [n for n in LOGINS if os.environ.get(n)]
    add("The core holds no logins", not held, f"Found {', '.join(held)}." if held else "No Workday or ServiceNow login is set here.")
    columns = {c["name"] for c in engine.store.query("PRAGMA table_info(worker)")}
    add("Only listed fields are stored", columns <= fields, f"Not on the list: {', '.join(sorted(columns - fields))}." if columns - fields else f"{len(columns)} fields stored, all on the list.")
    probe = {"id": "AP-000000000000", "template": "close_account", "worker_id": "0", "due": "2000-01-01"}
    try:
        reply = [engine.gateway.http.request("POST", "/requests", json=body, headers=engine.gateway.headers).status_code for body in ({**probe, "text": "anything"}, probe)]
        add("The gateway refuses free text and unapproved requests", reply == [422, 422], "Sent one of each. Both were refused." if reply == [422, 422] else f"The gateway answered {reply}.")
    except httpx.HTTPError as exc:
        add("The gateway refuses free text and unapproved requests", False, f"The gateway couldn't be reached ({type(exc).__name__}).")
    log = engine.audit.verify()
    add("The log hasn't been changed", log["ok"], f"{log['entries']} entries, each linked to the one before." if log["ok"] else f"The chain breaks at entry {log['broken_at']}.")
    return out
