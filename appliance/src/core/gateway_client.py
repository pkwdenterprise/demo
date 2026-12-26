"""The core's only way out. It can ask for these seven things and nothing else."""
import httpx


class GatewayError(Exception):
    pass


class Gateway:
    def __init__(self, http: httpx.Client, token: str):
        self.http, self.headers = http, {"Authorization": f"Bearer {token}"}

    def _call(self, method: str, path: str, body: dict | None = None):
        try:
            reply = self.http.request(method, path, json=body, headers=self.headers)
        except httpx.HTTPError as exc:
            raise GatewayError(f"The gateway couldn't be reached ({type(exc).__name__}).") from exc
        if reply.status_code != 200:
            try:
                detail = reply.json()["detail"]
            except (ValueError, KeyError):
                detail = ""
            raise GatewayError(detail if isinstance(detail, str) and detail else f"The gateway answered {reply.status_code}.")
        return reply.json()

    def status(self) -> dict:
        return self._call("GET", "/status")

    def workers(self) -> dict:
        return self._call("GET", "/workers")

    def access(self, worker_id: str) -> dict:
        return self._call("GET", f"/access/{worker_id}")

    def members(self, group: str) -> list[str]:
        return self._call("GET", f"/groups/{group}/members")

    def tickets(self) -> list[dict]:
        return self._call("GET", "/requests")

    def ticket(self, request_id: str) -> dict:
        return self._call("GET", f"/requests/{request_id}")

    def send(self, request: dict) -> dict:
        return self._call("POST", "/requests", request)
