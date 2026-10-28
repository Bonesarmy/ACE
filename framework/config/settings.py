"""Environment configuration loaded from env vars / .env (never hard-code secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    base_url: str | None
    use_demo_app: bool
    standard_user: str
    standard_password: str
    admin_user: str
    admin_password: str
    environment: str


def get_settings() -> Settings:
    base_url = os.getenv("BASE_URL") or None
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
