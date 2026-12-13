"""Failure evidence: console errors, network failures, env info, screenshots."""

from __future__ import annotations

import json
import platform
import re
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import ConsoleMessage, Page, Request, Response

from framework.utils.redact import redact

EVIDENCE_DIR = Path("test-results/evidence")


@dataclass
class PageEvidence:
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    network_failures: list[str] = field(default_factory=list)

    def attach(self, page: Page) -> None:
        page.on("console", self._on_console)
        page.on("pageerror", lambda exc: self.page_errors.append(redact(str(exc))))
        page.on("requestfailed", self._on_request_failed)
        page.on("response", self._on_response)

    def _on_console(self, msg: ConsoleMessage) -> None:
        if msg.type == "error":
            self.console_errors.append(redact(msg.text))

    def _on_request_failed(self, req: Request) -> None:
        self.network_failures.append(redact(f"{req.method} {req.url} failed: {req.failure}"))

    def _on_response(self, resp: Response) -> None:
        if resp.status >= 500:
            self.network_failures.append(redact(f"{resp.request.method} {resp.url} -> {resp.status}"))


def safe_name(nodeid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", nodeid)[:150]


def environment_info(browser_name: str | None, browser_version: str | None) -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "browser": browser_name or "n/a",
        "browser_version": browser_version or "n/a",
    }


def write_failure_evidence(
    nodeid: str, page: Page | None, evidence: PageEvidence | None, env: dict[str, str], longrepr: str
) -> Path:
    out = EVIDENCE_DIR / safe_name(nodeid)
    out.mkdir(parents=True, exist_ok=True)
    record: dict[str, object] = {"test": nodeid, "environment": env, "failure": redact(longrepr)[-4000:]}
    if evidence:
        record.update(
            console_errors=evidence.console_errors,
            page_errors=evidence.page_errors,
            network_failures=evidence.network_failures,
        )
    if page is not None and not page.is_closed():
        record["url"] = redact(page.url)
        page.screenshot(path=str(out / "screenshot.png"), full_page=True)
    (out / "evidence.json").write_text(redact(json.dumps(record, indent=2)))
    return out
