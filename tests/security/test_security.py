"""Safe, non-destructive security regression checks (authorised local DEMO app only)."""

import zipfile
from pathlib import Path

import pytest
from faker import Faker
from playwright.sync_api import APIRequestContext, Browser, BrowserContext, Page, expect

from framework.api.client import ItemsApi
from framework.config.settings import CREDENTIAL_VARS, ConfigError, Settings, get_settings
from framework.pages.catalogue_page import CataloguePage
from framework.pages.login_page import LoginPage
from framework.reporting.evidence import PageEvidence, write_failure_evidence
from framework.utils.redact import redact, register_secret, scrub_trace, scrub_traces

pytestmark = [pytest.mark.security, pytest.mark.regression]

EXPECTED_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "same-origin",
}


@pytest.mark.api
@pytest.mark.req("REQ-NFR-SEC-01")
@pytest.mark.risk("RSK-09")
@pytest.mark.parametrize("path", ["/", "/login", "/api/health"])
def test_security_headers_present(api_request: APIRequestContext, path: str) -> None:
    headers = api_request.get(path).headers
    for name, value in EXPECTED_HEADERS.items():
        assert headers.get(name) == value, f"{name} on {path}"
    assert "default-src 'self'" in headers.get("content-security-policy", "")


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-02")
@pytest.mark.risk("RSK-03")
def test_session_cookie_flags(login_page: LoginPage, context: BrowserContext, settings: Settings) -> None:
    login_page.open()
    login_page.login(settings.standard_user, settings.standard_password)
    expect(login_page.page.get_by_test_id("welcome")).to_be_visible()
    cookie = next(c for c in context.cookies() if c["name"] == "session")
    assert cookie["httpOnly"] is True
    assert cookie["sameSite"] == "Lax"
    # Secure flag intentionally not asserted: demo app runs over plain HTTP (documented gap RSK-09).


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-03")
@pytest.mark.risk("RSK-10")
def test_item_name_is_html_escaped(
    page: Page, items_api: ItemsApi, user_token: str, fake: Faker, created_items: list[int]
) -> None:
    marker = f"xss{fake.uuid4()[:8]}"
    payload = {"name": f"<img src=x onerror=window.{marker}=1>", "price": 1}
    created_items.append(items_api.create_item(payload, user_token).id)
    cat = CataloguePage(page)
    cat.open()
    expect(cat.rows.filter(has_text="<img src=x")).to_have_count(1)
    assert page.evaluate(f"typeof window.{marker}") == "undefined"


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-04")
def test_password_field_is_masked(login_page: LoginPage) -> None:
    login_page.open()
    expect(login_page.page.get_by_label("Password")).to_have_attribute("type", "password")


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_evidence_redaction_removes_secrets() -> None:
    raw = 'Authorization: Bearer abc.def-123 {"password": "hunter2"} token=xyz'
    out = redact(raw)
    assert "abc.def-123" not in out
    assert "hunter2" not in out
    assert "xyz" not in out
    assert out.count("[REDACTED]") == 3


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_failure_evidence_json_is_fully_redacted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    secret = "runtime-evidence-secret"
    register_secret(secret)
    monkeypatch.setenv("STANDARD_PASSWORD", "configured-evidence-secret")

    class FakePage:
        url = f"https://demo.invalid/login?token={secret}"

        def is_closed(self) -> bool:
            return False

        def screenshot(self, path: str, full_page: bool) -> None:
            assert full_page
            Path(path).touch()

    monkeypatch.setattr("framework.reporting.evidence.EVIDENCE_DIR", tmp_path)
    evidence = PageEvidence(
        console_errors=[f"console contained {secret}"],
        page_errors=[f"page error contained {secret}"],
        network_failures=[f"failed request with {secret}"],
    )
    out = write_failure_evidence(
        "tests/security/test_secret.py::test_failure",
        FakePage(),  # type: ignore[arg-type]
        evidence,
        {"browser": "chromium"},
        f"traceback contains {secret}",
    )

    stored = (out / "evidence.json").read_text()
    assert secret not in stored
    assert "configured-evidence-secret" not in stored
    assert "[REDACTED]" in stored


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_configured_secret_values_redacted_in_any_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STANDARD_PASSWORD", 'p@ss w"rd')
    raw = 'fill("p@ss w\\"rd") body=username=u&pw=p%40ss+w%22rd plain p@ss w"rd'
    out = redact(raw)
    assert "p@ss" not in out
    assert "p%40ss" not in out
    assert out.count("[REDACTED]") == 3


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_trace_archive_scrubbed_of_configured_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "S3cret-Admin!")
    trace = tmp_path / "trace.zip"
    with zipfile.ZipFile(trace, "w") as z:
        z.writestr("trace.trace", '{"method":"fill","params":{"value":"S3cret-Admin!"}}\n')
        z.writestr("resources/post.dat", "username=admin&password=S3cret-Admin%21")
        z.writestr("resources/shot.jpeg", b"\xff\xd8S3cret-Admin!")
    assert scrub_traces(tmp_path) == 1
    with zipfile.ZipFile(trace) as z:
        assert b"S3cret" not in z.read("trace.trace")
        assert b"S3cret" not in z.read("resources/post.dat")
        assert z.read("resources/shot.jpeg") == b"\xff\xd8S3cret-Admin!"  # images untouched


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("missing", ["unset", "empty"])
def test_real_target_without_credentials_fails_fast(monkeypatch: pytest.MonkeyPatch, missing: str) -> None:
    monkeypatch.setenv("BASE_URL", "https://target.invalid")
    for var in CREDENTIAL_VARS:
        monkeypatch.setenv(var, "set")
    if missing == "unset":
        monkeypatch.delenv("ADMIN_PASSWORD")
    else:
        monkeypatch.setenv("ADMIN_PASSWORD", "")
    with pytest.raises(ConfigError) as err:
        get_settings()
    assert str(err.value).endswith("credentials are missing: ADMIN_PASSWORD")


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-008")
def test_settings_repr_hides_configured_passwords(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BASE_URL", raising=False)
    monkeypatch.setenv("STANDARD_PASSWORD", "Std-Repr-Secret-1")
    monkeypatch.setenv("ADMIN_PASSWORD", "Adm-Repr-Secret-2")
    shown = repr(get_settings())
    assert "Std-Repr-Secret-1" not in shown
    assert "Adm-Repr-Secret-2" not in shown
    assert "standard_user=" in shown  # non-secret fields stay visible for debugging


# Browser (WHATWG application/x-www-form-urlencoded) encodings, written out by hand so the test does not
# reuse the code under test: '*' stays literal, '~' -> %7E, ' ' -> '+', '/' -> %2F, '(' -> %28.
BROWSER_FORMS = [
    ("Zq9*star(x)", "Zq9*star%28x%29", ["Zq9%2Astar%28x%29"]),
    ("Zq9 a/b~c!", "Zq9+a%2Fb%7Ec%21", ["Zq9%20a%2Fb~c%21", "Zq9+a%2Fb~c%21"]),
]


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-009")
@pytest.mark.parametrize(("password", "browser_form", "other_forms"), BROWSER_FORMS)
def test_redact_masks_browser_form_encoded_password(
    monkeypatch: pytest.MonkeyPatch, password: str, browser_form: str, other_forms: list[str]
) -> None:
    monkeypatch.setenv("STANDARD_PASSWORD", password)
    raw = f"fill({password}) body=user=u&pw={browser_form} " + " ".join(other_forms)
    out = redact(raw)
    assert "Zq9" not in out
    assert out.count("[REDACTED]") == 2 + len(other_forms)


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-009")
@pytest.mark.parametrize(("password", "browser_form", "other_forms"), BROWSER_FORMS)
def test_real_trace_scrubbed_of_browser_form_encoded_password(
    browser: Browser,
    base_url: str,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    password: str,
    browser_form: str,
    other_forms: list[str],
) -> None:
    """A real chromium trace of a login with the password; no form of it may survive scrubbing."""
    if not settings.use_demo_app:
        pytest.skip("submits wrong passwords for standard_user; demo app only (could lock out a real account)")
    monkeypatch.setenv("STANDARD_PASSWORD", password)
    trace = tmp_path / "trace.zip"
    context = browser.new_context(base_url=base_url)
    try:
        context.tracing.start(screenshots=True, snapshots=True)
        login = LoginPage(context.new_page())
        login.open()
        login.login("standard_user", password)  # rejected by the demo app; the form post is still traced
        expect(login.alert).to_have_text("Invalid username or password.")
        context.tracing.stop(path=trace)
    finally:
        context.close()

    def text_entries() -> bytes:
        with zipfile.ZipFile(trace) as z:
            names = [n for n in z.namelist() if not n.endswith((".jpeg", ".jpg", ".png"))]
            return b"\n".join(z.read(n) for n in names)

    # Control: the browser's own form encoding really is in the unscrubbed trace.
    assert browser_form.encode() in text_entries()
    assert scrub_trace(trace) is True
    scrubbed = text_entries()
    leaks = [form for form in (password, browser_form, *other_forms) if form.encode() in scrubbed]
    assert leaks == []
