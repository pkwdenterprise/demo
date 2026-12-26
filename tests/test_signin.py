"""Company sign-in against a stand-in identity provider that signs real tokens, and the limits on the demo menu."""
import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from conftest import APPROVER, EMPLOYEE, HRIS
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from simulator.server import Simulator

from portfolio.api import create_app
from wdkit import signin

ISSUER, APP = "https://login.example.com", "https://hr.example.com"
KEY, OTHER_KEY = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))


class Provider:
    """`change` edits the claims, and `sign` replaces the signing step."""

    def __init__(self):
        self.change, self.sign, self.worker, self.asked = {}, None, HRIS, {}

    def __call__(self, request):
        path = request.url.path
        if path.endswith("openid-configuration"):
            return httpx.Response(200, json={"issuer": ISSUER, "authorization_endpoint": ISSUER + "/authorize", "token_endpoint": ISSUER + "/token", "jwks_uri": ISSUER + "/keys"})
        if path == "/keys":
            return httpx.Response(200, json={"keys": [{**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())), "kid": "k1", "use": "sig", "alg": "RS256"}]})
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        if challenge != self.asked["code_challenge"] or form["redirect_uri"] != self.asked["redirect_uri"] or not request.headers["authorization"].startswith("Basic "):
            return httpx.Response(400, json={"error": "invalid_grant"})
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": "hr-app", "sub": "u1", "iat": now, "exp": now + 300, "nonce": self.asked["nonce"], "employee_id": self.worker, **self.change}
        claims = {k: v for k, v in claims.items() if v is not None}
        token = self.sign(claims) if self.sign else jwt.encode(claims, KEY, "RS256", {"kid": "k1"})
        return httpx.Response(200, json={"id_token": token, "access_token": "x", "token_type": "Bearer"})


@pytest.fixture
def idp():
    return Provider()


@pytest.fixture
def auth(idp):
    return signin.OidcSignIn(signin.OidcSettings(ISSUER, "hr-app", APP, "s3cret"), httpx.Client(transport=httpx.MockTransport(idp)))


@pytest.fixture
def browser(ctx, auth):
    with TestClient(create_app(ctx, auth), base_url=APP, follow_redirects=False) as client:
        yield client


def start(browser, idp):
    reply = browser.get("/auth/login")
    idp.asked = {k: v[0] for k, v in parse_qs(urlsplit(reply.headers["location"]).query).items()}
    return idp.asked["state"]


def sign_in(browser, idp, **query):
    state = start(browser, idp)
    return browser.get("/auth/callback", params={"code": "c", "state": state, **query})


def test_the_whole_flow(browser, idp, ctx):
    assert browser.get("/api/session").json()["personas"] == []
    assert browser.get("/api/integration").status_code == 401
    reply = sign_in(browser, idp)
    cookie = next(c for c in reply.headers.get_list("set-cookie") if "wd_session" in c)
    assert reply.headers["location"] == "/" and all(x in cookie for x in ("__Host-", "HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    assert [p["id"] for p in browser.get("/api/session").json()["personas"]] == [HRIS]
    assert browser.get("/api/integration").status_code == 200
    assert browser.post("/api/payroll/ask", json={"question": "21013"}).status_code == 403  # their own role still applies
    old = dict(browser.cookies)
    assert browser.post("/auth/logout").status_code == 200
    browser.cookies.update(old)
    assert browser.get("/api/integration").status_code == 401  # the old cookie is dead on the server too
    assert ("auth.sign_in", "ok") in {(e["action"], e["outcome"]) for e in ctx.audit.recent()}


def test_the_persona_header_means_nothing(browser, idp):
    assert browser.get("/api/integration", headers={"X-Demo-User": HRIS}).status_code == 401
    idp.worker = EMPLOYEE
    sign_in(browser, idp)
    assert browser.get("/api/integration", headers={"X-Demo-User": HRIS}).status_code == 403


@pytest.mark.parametrize("change", [
    {"aud": "another-app"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "old"}, {"nonce": None}, {"exp": None},
    {"azp": "another-app"}, {"employee_id": None}, {"employee_id": 21004}, {"employee_id": [HRIS]}, {"iat": int(time.time()) + 9999},
])
def test_bad_claims_are_refused(browser, idp, change):
    idp.change = change
    assert sign_in(browser, idp).headers["location"] == "/?signin=failed"
    assert browser.get("/api/integration").status_code == 401


@pytest.mark.parametrize("sign", [
    lambda c: jwt.encode(c, OTHER_KEY, "RS256", {"kid": "k1"}), lambda c: jwt.encode(c, OTHER_KEY, "RS256", {"kid": "k2"}),
    lambda c: jwt.encode(c, None, "none", {"kid": "k1"}), lambda c: jwt.encode(c, "s3cret" * 8, "HS256", {"kid": "k1"}), lambda c: "junk",
])
def test_bad_signatures_are_refused(browser, idp, sign):
    idp.sign = sign
    assert sign_in(browser, idp).headers["location"] == "/?signin=failed"


def test_state_belongs_to_one_browser_and_one_use(browser, idp):
    assert sign_in(browser, idp, state="guess").headers["location"] == "/?signin=failed"
    state = start(browser, idp)
    cookies = dict(browser.cookies)
    browser.cookies.clear()
    assert browser.get("/auth/callback", params={"code": "c", "state": state}).headers["location"] == "/?signin=failed"  # another browser
    browser.cookies.update(cookies)
    assert browser.get("/auth/callback", params={"code": "c", "state": state}).headers["location"] == "/"
    browser.cookies.update(cookies)
    assert browser.get("/auth/callback", params={"code": "c", "state": state}).headers["location"] == "/?signin=failed"  # used


def test_people_outside_the_policy_get_no_session(browser, idp, ctx):
    idp.worker = "99999"
    assert sign_in(browser, idp).headers["location"] == "/?signin=unknown"
    assert browser.get("/api/session").json()["personas"] == []


def test_changes_must_come_from_this_site(browser, idp):
    sign_in(browser, idp)
    path = "/api/integration/INT-701/dry-run"
    assert browser.post(path, headers={"Origin": "https://evil.example"}).status_code == 401
    assert browser.post(path, headers={"Origin": APP}).status_code == 200


def test_sessions_expire(browser, idp, auth):
    sign_in(browser, idp)
    auth._sessions = {k: (w, time.time() - 1) for k, (w, _) in auth._sessions.items()}
    assert browser.get("/api/integration").status_code == 401


def test_real_requests_cannot_be_reset(browser, idp):
    idp.worker = APPROVER
    sign_in(browser, idp)
    assert browser.post("/api/reset").status_code == 403


def test_the_provider_being_down_is_not_a_crash(ctx):
    down = signin.OidcSignIn(signin.OidcSettings(ISSUER, "hr-app", APP), httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))))
    with TestClient(create_app(ctx, down), base_url=APP, follow_redirects=False) as client:
        assert client.get("/auth/login").headers["location"] == "/?signin=failed"


def test_settings_are_checked(monkeypatch):
    monkeypatch.setenv("WDKIT_AUTH", "oidc")
    with pytest.raises(RuntimeError, match="OIDC_ISSUER"):
        signin.from_env()
    monkeypatch.setenv("WDKIT_AUTH", "none")
    with pytest.raises(RuntimeError, match="demo or oidc"):
        signin.from_env()
    with pytest.raises(RuntimeError, match="https"):
        signin.OidcSignIn(signin.OidcSettings("http://login.example.com", "a", APP))
    assert "s3cret" not in repr(signin.OidcSettings(ISSUER, "a", APP, "s3cret"))


# ---- the demo menu ----
def test_the_demo_menu_refuses_a_real_tenant(ctx):
    object.__setattr__(ctx.client.s, "tenant", "acme_prod")
    with pytest.raises(RuntimeError, match="isn't a login"), TestClient(create_app(ctx)):
        pass
    with pytest.raises(RuntimeError, match="isn't a login"):
        Simulator(ctx)


def test_the_demo_only_answers_on_this_computer(ctx):
    with TestClient(create_app(ctx), base_url="http://evil.example") as client:
        assert client.get("/api/session").status_code == 400
        assert client.get("/api/health").status_code == 200
        assert client.get("/auth/login", headers={"Host": "localhost"}).status_code == 404
