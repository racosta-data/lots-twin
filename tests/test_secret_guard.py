import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_no_secrets.py"

# Built at run time so this file never contains a string that looks like a real secret
GITHUB_TOKEN = "gh" + "p_" + "A" * 36
AWS_KEY = "AK" + "IA" + "B" * 16
PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"
ASSIGNED = "CDSE_CLIENT" + "_SECRET=" + "x7Qp" * 8


def run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repo, capture_output=True, text=True, check=False)


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True, capture_output=True
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    return tmp_path


def stage(repo: Path, name: str, content: str | bytes = "x") -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    git(repo, "add", "-f", name)


def test_a_clean_file_passes(repo: Path) -> None:
    stage(repo, "src/app.py", "print('hello')\n")
    result = run(repo, "--staged")
    assert result.returncode == 0
    assert "OK" in result.stdout


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        "sub/.env",
        ".env.local",
        "data/probe.json",
        "data/raw/x.csv",
        "pkg/__pycache__/a.cpython-314.pyc",
        "m.pyc",
        ".coverage",
        "x.zip",
        "S2B_X.SAFE",
        "scene.tif",
        "out.parquet",
        "k.pem",
        ".venv/bin/python",
    ],
)
def test_forbidden_paths_are_blocked(repo: Path, name: str) -> None:
    stage(repo, name)
    result = run(repo, "--staged")
    assert result.returncode == 1
    assert name in result.stdout


@pytest.mark.parametrize("name", [".env.example", ".env.sample", "data/.gitkeep", "data/raw/.gitkeep"])
def test_placeholders_are_allowed(repo: Path, name: str) -> None:
    stage(repo, name)
    assert run(repo, "--staged").returncode == 0


@pytest.mark.parametrize("secret", [GITHUB_TOKEN, AWS_KEY, PRIVATE_KEY, ASSIGNED, f'"api_key": "{"z9" * 12}"'])
def test_secret_looking_content_is_blocked_and_never_printed(repo: Path, secret: str) -> None:
    stage(repo, "notes.txt", f"first line\n{secret}\n")
    result = run(repo, "--staged")
    assert result.returncode == 1
    assert "notes.txt:2" in result.stdout
    assert secret not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "line",
    [
        "client_secret=s3cret",
        "token = other_function(x)",
        "TOKEN_URL = 'https://a.example/token'",
        "def f(token: str | None = None):",
        f"{ASSIGNED}  # secret-scan: allow",
        "password = cdse.strip_paste_markers(getpass.getpass('x'))",
        "access_token = some.module.function_with_a_long_name(arg)",
    ],
)
def test_ordinary_code_is_not_flagged(repo: Path, line: str) -> None:
    stage(repo, "code.py", line + "\n")
    assert run(repo, "--staged").returncode == 0


def test_binary_files_are_skipped(repo: Path) -> None:
    stage(repo, "image.bin", b"\0\0" + ASSIGNED.encode())
    assert run(repo, "--staged").returncode == 0


def test_the_staged_version_is_what_counts(repo: Path) -> None:
    stage(repo, "config.txt", ASSIGNED + "\n")
    (repo / "config.txt").write_text("clean now\n")  # changed in the folder but not staged again
    assert run(repo, "--staged").returncode == 1


def test_tracked_mode_checks_everything_git_knows(repo: Path) -> None:
    stage(repo, "ok.py", "x = 1\n")
    stage(repo, ".env", "A=1\n")
    git(repo, "commit", "-q", "-m", "c")
    assert run(repo, "--tracked").returncode == 1
    git(repo, "rm", "-q", "--cached", ".env")
    git(repo, "commit", "-q", "-m", "remove")
    assert run(repo, "--tracked").returncode == 0


def test_range_mode_catches_a_secret_added_and_removed_in_the_same_range(repo: Path) -> None:
    stage(repo, "a.py", "x = 1\n")
    git(repo, "commit", "-q", "-m", "base")
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    stage(repo, ".env", "A=1\n")
    git(repo, "commit", "-q", "-m", "oops")
    git(repo, "rm", "-q", "-f", ".env")
    git(repo, "commit", "-q", "-m", "fix")
    assert run(repo, "--tracked").returncode == 0  # the final tree is clean...
    result = run(repo, "--range", f"{base}..HEAD")
    assert result.returncode == 1  # ...but the history of the range is not
    assert ".env" in result.stdout


def test_outside_a_repository_it_fails_clearly(tmp_path: Path) -> None:
    result = run(tmp_path, "--staged")
    assert result.returncode != 0
    assert "git" in (result.stdout + result.stderr).lower()


def test_one_mode_is_required(repo: Path) -> None:
    assert run(repo).returncode == 2


def test_staged_mode_only_looks_at_what_is_about_to_be_committed(repo: Path) -> None:
    stage(repo, ".env", "A=1\n")
    git(repo, "commit", "-q", "-m", "already there")
    stage(repo, "clean.py", "x = 1\n")
    assert run(repo, "--staged").returncode == 0  # the old file is not part of this commit
    assert run(repo, "--tracked").returncode == 1  # but it is still in the repository
