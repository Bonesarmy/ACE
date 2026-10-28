"""Environment configuration loaded from env vars / .env (never hard-code secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    base_url: str | None
    use_demo_app: bool
    standard_user: str
    # repr=False: failure tracebacks print fixture arguments, so the repr must never carry a password.
    standard_password: str = field(repr=False)
    admin_user: str
    admin_password: str = field(repr=False)
    environment: str


CREDENTIAL_VARS = ("STANDARD_USER", "STANDARD_PASSWORD", "ADMIN_USER", "ADMIN_PASSWORD")


class ConfigError(RuntimeError):
    """Raised when a real target is configured without its credentials."""


def get_settings() -> Settings:
    base_url = os.getenv("BASE_URL") or None
    if base_url and (missing := [v for v in CREDENTIAL_VARS if not os.getenv(v)]):
        # Never send the demo credentials to a real target.
        raise ConfigError(f"BASE_URL is set but credentials are missing: {', '.join(missing)}")
    return Settings(
        base_url=base_url,
        use_demo_app=base_url is None,
        # Defaults are the PUBLICLY KNOWN credentials of the local DEMO app only.
        standard_user=(os.getenv("STANDARD_USER") or "standard_user"),
        standard_password=(os.getenv("STANDARD_PASSWORD") or "Demo-Pass-123"),
        admin_user=(os.getenv("ADMIN_USER") or "admin_user"),
        admin_password=(os.getenv("ADMIN_PASSWORD") or "Admin-Pass-456"),
        environment=(os.getenv("TEST_ENV") or "demo-local"),
    )
