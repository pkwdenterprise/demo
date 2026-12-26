"""Who is asking? Two ways to answer, chosen with WDKIT_AUTH.

demo  The browser names a person from a menu. It proves nothing, so it only runs against the demo tenant,
      and only for requests addressed to this computer.
oidc  The client's own single sign-on, through OpenID Connect: authorization code flow with PKCE. The browser
      holds one random session cookie and never sees a token.

Sessions live in memory. A restart signs everyone out, and one process serves all requests.
"""
import base64
import hashlib
import hmac
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import quote, urlencode, urlsplit

import httpx
import jwt

DEMO_TENANT = "larkfield_demo"
LOCAL = {"127.0.0.1", "localhost", "::1"}
ALGORITHMS = ["RS256", "PS256", "ES256"]  # never "none", and never a shared-secret algorithm
LOGIN_SECONDS, SESSION_SECONDS, MAX_PENDING = 600, 8 * 3600, 1000


class SignInFailed(Exception):
    pass


class DemoSignIn:
    mode = "demo"

    def check_tenant(self, tenant: str) -> None:
        if tenant != DEMO_TENANT:
            raise RuntimeError(f"The demo persona menu isn't a login, so it can't be used with tenant '{tenant}'. Set WDKIT_AUTH=oidc.")

    def host_ok(self, host: str | None) -> bool:
        return host in LOCAL

    def user(self, request) -> str | None:
        return request.headers.get("x-demo-user")


@dataclass(frozen=True)
class OidcSettings:
    issuer: str
    client_id: str
    public_url: str  # where people open this app, for example https://hr-tools.example.com
    client_secret: str = field(default="", repr=False)
    worker_claim: str = "employee_id"  # the claim that holds the Workday worker ID

    @classmethod
    def from_env(cls) -> "OidcSettings":
        e = os.environ.get
        needed = {n: e(n, "") for n in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_PUBLIC_URL")}
        if missing := [n for n, v in needed.items() if not v]:
            raise RuntimeError(f"WDKIT_AUTH=oidc also needs {', '.join(missing)}.")
        return cls(*needed.values(), e("OIDC_CLIENT_SECRET", ""), e("OIDC_WORKER_CLAIM", "employee_id"))


class OidcSignIn:
    mode = "oidc"

    def __init__(self, settings: OidcSettings, http: httpx.Client | None = None):
        self.s, self.http = settings, http or httpx.Client(timeout=15)
        self.origin = settings.public_url.rstrip("/")
        for url in (settings.issuer, self.origin):
            _require_https(url)
        self.secure = self.origin.startswith("https://")
        prefix = "__Host-" if self.secure else ""
        self.session_cookie, self.login_cookie = prefix + "wd_session", prefix + "wd_login"
        self.redirect_uri = self.origin + "/auth/callback"
        self._pending: dict[str, dict] = {}
        self._sessions: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        self._meta: dict | None = None
        self._keys: dict = {}

    def check_tenant(self, tenant: str) -> None:
        """Any tenant will do: people have proven who they are."""

    def host_ok(self, host: str | None) -> bool:
        return host == urlsplit(self.origin).hostname

    # ---- signing in ----
    def begin(self) -> tuple[str, str]:
        """Returns the address to send the browser to, and the state it must bring back in a cookie."""
        meta = self._metadata()
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        with self._lock:
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if v["until"] > now}
            while len(self._pending) >= MAX_PENDING:
                self._pending.pop(next(iter(self._pending)))
            self._pending[state] = {"nonce": nonce, "verifier": verifier, "until": now + LOGIN_SECONDS}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = urlencode({
            "response_type": "code", "client_id": self.s.client_id, "redirect_uri": self.redirect_uri, "scope": "openid profile",
            "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
        })
        return meta["authorization_endpoint"] + ("&" if "?" in meta["authorization_endpoint"] else "?") + query, state

    def finish(self, code: str | None, state: str | None, cookie: str | None) -> str:
        """Returns the worker ID the identity provider vouches for."""
        if not code or not state or not cookie or not hmac.compare_digest(state.encode(), cookie.encode()):
            raise SignInFailed("This sign-in wasn't started in this browser.")
        with self._lock:
            login = self._pending.pop(state, None)  # one use only
        if not login or login["until"] < time.time():
            raise SignInFailed("This sign-in expired.")
        claims = self._verify(self._exchange(code, login["verifier"]))
        if not hmac.compare_digest(str(claims["nonce"]).encode(), login["nonce"].encode()):
            raise SignInFailed("The token belongs to another sign-in.")
        worker = claims.get(self.s.worker_claim)
        if not isinstance(worker, str) or not worker:
            raise SignInFailed(f"The token has no '{self.s.worker_claim}' claim.")
        return worker

    # ---- sessions ----
    def open_session(self, worker_id: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()
            self._sessions = {k: v for k, v in self._sessions.items() if v[1] > now}
            self._sessions[_digest(token)] = (worker_id, now + SESSION_SECONDS)
        return token

    def close_session(self, token: str | None) -> None:
        with self._lock:
            self._sessions.pop(_digest(token or ""), None)

    def user(self, request) -> str | None:
        found = self._sessions.get(_digest(request.cookies.get(self.session_cookie, "")))
        if not found or found[1] < time.time():
            return None
        # The cookie travels by itself, so a change must also come from this site's own pages.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin is not None and origin != self.origin:
            return None
        return found[0]

    # ---- talking to the identity provider ----
    def _metadata(self) -> dict:
        if self._meta is None:
            meta = self._json(self.http.get, self.s.issuer.rstrip("/") + "/.well-known/openid-configuration")
            if meta.get("issuer") != self.s.issuer:
                raise SignInFailed("The identity provider's issuer doesn't match OIDC_ISSUER.")
            for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                if not isinstance(meta.get(name), str):
                    raise SignInFailed(f"The identity provider doesn't list a {name}.")
                try:
                    _require_https(meta[name])
                except RuntimeError as exc:
                    raise SignInFailed(str(exc)) from exc
            self._meta = meta
        return self._meta

    def _exchange(self, code: str, verifier: str) -> str:
        meta = self._metadata()
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri, "code_verifier": verifier}
        auth, methods = None, meta.get("token_endpoint_auth_methods_supported", ["client_secret_basic"])
        if self.s.client_secret and "client_secret_basic" in methods:
            auth = (quote(self.s.client_id, safe=""), quote(self.s.client_secret, safe=""))
        else:
            form["client_id"] = self.s.client_id
            if self.s.client_secret:
                form["client_secret"] = self.s.client_secret
        reply = self._json(self.http.post, meta["token_endpoint"], data=form, **({"auth": auth} if auth else {}))
        if not isinstance(reply.get("id_token"), str):
            raise SignInFailed("The identity provider didn't return an ID token.")
        return reply["id_token"]

    def _verify(self, token: str) -> dict:
        try:
            header = jwt.get_unverified_header(token)
            claims = jwt.decode(
                token, self._key(header.get("kid")), algorithms=ALGORITHMS, audience=self.s.client_id, issuer=self.s.issuer,
                leeway=60, options={"require": ["exp", "iat", "sub", "aud", "iss", "nonce"]},
            )
        except jwt.PyJWTError as exc:
            raise SignInFailed(f"The ID token isn't valid: {exc}") from exc
        if claims.get("azp", self.s.client_id) != self.s.client_id:
            raise SignInFailed("The ID token was issued to another app.")
        return claims

    def _key(self, kid: str | None):
        if kid not in self._keys:  # first use, or the provider rotated its keys
            found = jwt.PyJWKSet.from_dict(self._json(self.http.get, self._metadata()["jwks_uri"]))
            self._keys = {k.key_id: k for k in found.keys if k.public_key_use in (None, "sig")}
        if kid not in self._keys:
            raise SignInFailed("The ID token was signed with an unknown key.")
        return self._keys[kid]

    @staticmethod
    def _json(call, url: str, **kwargs) -> dict:
        try:
            reply = call(url, headers={"Accept": "application/json"}, **kwargs)
            reply.raise_for_status()
            data = reply.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SignInFailed(f"The identity provider didn't answer as expected ({type(exc).__name__}).") from exc
        if not isinstance(data, dict):
            raise SignInFailed("The identity provider didn't answer as expected.")
        return data


def from_env() -> DemoSignIn | OidcSignIn:
    mode = os.environ.get("WDKIT_AUTH", "demo")
    if mode == "demo":
        return DemoSignIn()
    if mode == "oidc":
        return OidcSignIn(OidcSettings.from_env())
    raise RuntimeError(f"WDKIT_AUTH has to be demo or oidc, not '{mode}'.")


def _require_https(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in LOCAL):
        raise RuntimeError(f"Sign-in needs an https address: {url}")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
