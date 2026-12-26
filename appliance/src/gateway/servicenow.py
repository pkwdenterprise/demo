"""Talks to ServiceNow's Table API. It reads who is in the listed groups, and raises and reads its own tickets."""
import re

import httpx

LABEL = "Private AI Appliance"  # marks the appliance's own tickets


class ServiceNowError(Exception):
    pass


class ServiceNow:
    def __init__(self, http: httpx.Client, table: str, groups: dict[str, str]):
        self.http, self.table, self.groups = http, table, groups

    def _call(self, method: str, table: str, params: dict, body: dict | None = None):
        try:
            reply = self.http.request(method, f"/api/now/table/{table}", params=params, json=body, headers={"Accept": "application/json"})
        except httpx.HTTPError as exc:
            raise ServiceNowError(f"ServiceNow couldn't be reached ({type(exc).__name__}).") from exc
        # A developer instance that is asleep answers with a web page, so check for JSON as well.
        if reply.status_code not in (200, 201) or "json" not in reply.headers.get("content-type", ""):
            hint = {401: "Check the user name and password.", 403: "The account isn't allowed to do this."}.get(reply.status_code, "The instance may be asleep or restarting.")
            raise ServiceNowError(f"ServiceNow answered {reply.status_code} for {table}. {hint}")
        return reply.json()["result"]

    def access(self, worker_id: str) -> dict:
        users = self._call("GET", "sys_user", {"sysparm_query": f"employee_number={worker_id}", "sysparm_fields": "employee_number,active", "sysparm_limit": "5"})
        # ServiceNow ignores a condition it doesn't understand and returns everyone, so check each row.
        users = [u for u in users if u["employee_number"] == worker_id]
        rows = self._call("GET", "sys_user_grmember", {
            "sysparm_query": f"user.employee_number={worker_id}", "sysparm_fields": "user.employee_number,group.name", "sysparm_limit": "500"})
        names = {r["group.name"] for r in rows if r["user.employee_number"] == worker_id}
        return {"exists": bool(users), "active": any(u["active"] == "true" for u in users), "groups": sorted(k for k, n in self.groups.items() if n in names)}

    def ticket(self, request_id: str) -> dict | None:
        rows = self._call("GET", self.table, {
            "sysparm_query": f"correlation_id={request_id}", "sysparm_fields": "number,state,correlation_id", "sysparm_limit": "5"})
        found = next((r for r in rows if r["correlation_id"] == request_id), None)
        return found and _state(found)

    def tickets(self) -> list[dict]:
        """The appliance's own tickets, newest first. Never anyone else's, and never their text."""
        rows = self._call("GET", self.table, {
            "sysparm_query": f"correlation_display={LABEL}^ORDERBYDESCsys_created_on", "sysparm_fields": "number,state,correlation_id,correlation_display", "sysparm_limit": "200"})
        return [{"id": r["correlation_id"], **_state(r)} for r in rows if r["correlation_display"] == LABEL and re.fullmatch(r"AP-[0-9A-F]{12}", r["correlation_id"])]

    def members(self, group: str) -> list[str]:
        name = self.groups[group]
        rows = self._call("GET", "sys_user_grmember", {
            "sysparm_query": f"group.name={name}^user.active=true", "sysparm_fields": "user.employee_number,group.name,user.active", "sysparm_limit": "1000"})
        return sorted({r["user.employee_number"] for r in rows if r["group.name"] == name and r["user.active"] == "true" and r["user.employee_number"]})

    def raise_ticket(self, request_id: str, title: str, text: str) -> dict:
        """Asking twice gives the same ticket."""
        if existing := self.ticket(request_id):
            return existing
        self._call("POST", self.table, {"sysparm_fields": "number"}, {
            "short_description": title, "description": text, "correlation_id": request_id, "correlation_display": LABEL})
        if not (made := self.ticket(request_id)):
            raise ServiceNowError("ServiceNow accepted the ticket but didn't store its reference. Check that the account may set correlation_id.")
        return made


def _state(row: dict) -> dict:
    """3 is Closed Complete. Closed Incomplete (4) and Closed Skipped (7) ended without the work."""
    return {"number": row["number"], "open": row["state"] not in ("3", "4", "7"), "skipped": row["state"] in ("4", "7")}
