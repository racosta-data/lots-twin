import importlib.util
import io
import json
import shutil
import sys
import urllib.error
from email.message import Message
from pathlib import Path
from types import ModuleType

import pytest

from tests.conftest import ROOT

NAME = "S2B_MSIL2A_20251226T153629_N0511_R068_T18PWT_20251226T204954.SAFE"
PRODUCT = {
    "Id": "id-1",
    "Name": NAME,
    "ContentLength": 650_000_000,
    "ContentDate": {"Start": "2025-12-26T15:36:29Z"},
    "Checksum": [{"Algorithm": "MD5", "Value": "ABC123"}],
    "Attributes": [{"Name": "cloudCover", "Value": 3.0}],
}


@pytest.fixture
def probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The probe script, pointed at a temporary repository root so it never touches the real .env or data."""
    (tmp_path / "config/rules").mkdir(parents=True)
    shutil.copy(ROOT / "config/rules/v1.yaml", tmp_path / "config/rules/v1.yaml")
    spec = importlib.util.spec_from_file_location("pr1_probe_under_test", ROOT / "scripts" / "pr1_probe.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("CDSE_USERNAME", raising=False)
    calls: dict[str, list] = {"search": [], "token": [], "download": []}
    monkeypatch.setattr(
        module.cdse, "search_all", lambda url, token=None, **k: (calls["search"].append(token) or [PRODUCT], {})
    )
    monkeypatch.setattr(module.cdse, "get_token", lambda *a, **k: calls["token"].append(a) or "client-token")
    monkeypatch.setattr(
        module.cdse,
        "download_with_md5",
        lambda pid, token, dest, **k: (
            calls["download"].append(token) or {"path": str(dest), "bytes": 1, "seconds": 0.1, "md5": "abc123"}
        ),
    )
    module.calls = calls
    return module


def run(module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *flags: str) -> dict:
    monkeypatch.setattr(sys, "argv", ["pr1_probe.py", "--out", str(tmp_path / "out"), *flags])
    assert module.main() == 0
    return json.loads(next((tmp_path / "out").glob("pr1-*.json")).read_text())


def test_without_credentials_the_search_runs_without_a_token(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = run(probe, tmp_path, monkeypatch)
    assert probe.calls["search"] == [None]
    assert probe.calls["token"] == []
    assert report["summary"]["products"] == 1
    assert report["summary"]["with_md5"] == 1
    assert "download" not in report


def test_with_credentials_the_search_uses_the_token(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CDSE_CLIENT_ID", "id")
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "secret")
    run(probe, tmp_path, monkeypatch)
    assert probe.calls["token"] == [("id", "secret")]
    assert probe.calls["search"] == ["client-token"]


def test_a_download_without_any_login_is_skipped_with_a_clear_reason(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = run(probe, tmp_path, monkeypatch, "--download")
    assert "--password-auth" in report["download"]["skipped"]
    assert probe.calls["download"] == []


def test_the_account_login_is_used_for_the_download_and_the_md5_is_compared(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "password_token", lambda: "login-token")
    report = run(probe, tmp_path, monkeypatch, "--download", "--password-auth")
    assert probe.calls["download"] == ["login-token"]
    assert report["download"]["md5_matches"] is True  # the published MD5 is compared in lower case
    assert probe.calls["search"] == [None]


def test_a_rejected_download_is_reported_with_the_server_reason_and_never_crashes(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = Message()
    headers["WWW-Authenticate"] = "Bearer realm=test"

    def refuse(*args: object, **kwargs: object) -> dict:
        raise urllib.error.HTTPError("https://x", 401, "Unauthorized", headers, io.BytesIO(b"token not accepted"))

    monkeypatch.setattr(probe.cdse, "download_with_md5", refuse)
    monkeypatch.setattr(probe, "password_token", lambda: "login-token")
    report = run(probe, tmp_path, monkeypatch, "--download", "--password-auth")
    assert "401" in report["download"]["error"]
    assert "token not accepted" in report["download"]["error"]
    assert "login-token" not in json.dumps(report)


def test_a_failed_login_is_reported_without_leaking_the_password(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> str:
        raise ValueError("bad login")

    monkeypatch.setattr(probe, "password_token", fail)
    report = run(probe, tmp_path, monkeypatch, "--download", "--password-auth")
    assert report["download"]["error"].startswith("login failed")


def test_a_different_md5_is_reported_as_not_matching(
    probe: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "password_token", lambda: "login-token")
    monkeypatch.setattr(
        probe.cdse,
        "download_with_md5",
        lambda pid, token, dest, **k: {"path": str(dest), "bytes": 1, "seconds": 0.1, "md5": "different"},
    )
    report = run(probe, tmp_path, monkeypatch, "--download", "--password-auth")
    assert report["download"]["md5_matches"] is False
    assert report["download"]["published_md5"] == "abc123"


def test_an_empty_password_is_caught_before_asking_the_server(
    probe: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": "me@example.org")
    monkeypatch.setattr(
        probe.getpass, "getpass", lambda prompt="": "\x1b[200~\x1b[201~"
    )  # a paste that carried nothing
    asked: list[str] = []
    monkeypatch.setattr(probe.cdse, "get_token_password", lambda *a, **k: asked.append("server") or "tok")
    with pytest.raises(ValueError, match="arrived empty"):
        probe.password_token()
    assert asked == []


def test_an_empty_email_is_caught_too(probe: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": "   ")
    monkeypatch.setattr(probe.getpass, "getpass", lambda prompt="": "pw")
    with pytest.raises(ValueError, match="arrived empty"):
        probe.password_token()


def test_the_login_shows_lengths_but_never_the_values(
    probe: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": "me@example.org")
    monkeypatch.setattr(probe.getpass, "getpass", lambda prompt="": "\x1b[200~My-Secret-Pw\x1b[201~")
    seen: list[tuple[str, str]] = []
    monkeypatch.setattr(probe.cdse, "get_token_password", lambda u, p, **k: seen.append((u, p)) or "tok")
    assert probe.password_token() == "tok"
    out = capsys.readouterr().out
    assert seen == [("me@example.org", "My-Secret-Pw")]  # the paste markers were removed
    assert "email 14 characters, password 12 characters" in out
    assert "My-Secret-Pw" not in out
    assert "me@example.org" not in out
