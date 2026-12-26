"""Everything the gateway needs to know, from environment variables and two files. The core has none of this."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from wdkit.privacy import FieldPolicy
from wdkit.workday import Settings as WorkdaySettings

CONFIG = Path(os.environ.get("APPLIANCE_CONFIG", Path(__file__).resolve().parents[2] / "config"))


@dataclass(frozen=True)
class Settings:
    workday: WorkdaySettings = field(repr=False)
    servicenow_url: str
    servicenow_user: str
    servicenow_password: str = field(repr=False)
    token: str = field(repr=False)  # what the core must present
    fields: FieldPolicy = field(repr=False)
    requests: dict = field(repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        names = ("WORKDAY_BASE_URL", "WORKDAY_TENANT", "WORKDAY_USERNAME", "WORKDAY_PASSWORD", "SERVICENOW_URL", "SERVICENOW_USERNAME", "SERVICENOW_PASSWORD", "GATEWAY_TOKEN")
        have = {n: os.environ.get(n, "") for n in names}
        if missing := [n for n, v in have.items() if not v]:
            raise RuntimeError(f"The gateway needs {', '.join(missing)}.")
        url, tenant, user, password, sn, sn_user, sn_password, token = have.values()
        for name, value in (("WORKDAY_BASE_URL", url), ("SERVICENOW_URL", sn)):
            require_https(name, value)
        return cls(WorkdaySettings(url, tenant, user, password, user), sn, sn_user, sn_password, token, FieldPolicy.load(CONFIG / "fields.yaml", token),
                   yaml.safe_load((CONFIG / "requests.yaml").read_text()))


def require_https(name: str, url: str) -> None:
    """Passwords travel on these connections. Plain http is only for a stand-in on this computer or in the same Docker network."""
    parts = urlsplit(url)
    local = parts.hostname and ("." not in parts.hostname or parts.hostname == "127.0.0.1")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise RuntimeError(f"{name} must be an https address.")
