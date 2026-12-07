"""PR1 probe: can we search Barranquilla, and does the checksum exist for A2?

Usage (from the repo root, with the venv active):
    python scripts/pr1_probe.py                                  # search only, no download
    python scripts/pr1_probe.py --download --password-auth       # also download ONE product and compare MD5

No stored secret is needed. The search runs without a token unless CDSE_CLIENT_ID and CDSE_CLIENT_SECRET
are set (environment or a local .env file that git ignores). With --password-auth the account email and
password are asked at run time and never stored. Nothing secret is ever printed. The report is written
to data/probes/ and contains no secrets.
"""

import argparse
import getpass
import json
import os
import sys
import urllib.error
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lots_twin.pipeline import cdse  # noqa: E402
from lots_twin.pipeline.storage import safe_name  # noqa: E402

JSON = dict[str, Any]


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--download", action="store_true", help="download one product and compare MD5")
    ap.add_argument(
        "--password-auth",
        action="store_true",
        help="use your account login for the download only (asked at run time, never stored)",
    )
    ap.add_argument("--out", default=str(ROOT / "data" / "probes"))
    return ap.parse_args()


def read_credentials() -> tuple[str, str] | None:
    """Optional client credentials. None means: search without a token."""
    env_file = ROOT / ".env"
    cdse.load_dotenv(env_file)
    if env_file.exists() and not cdse.env_file_is_private(env_file):
        print("WARNING: .env can be read by other users. Run: chmod 600 .env")
    client_id, secret = os.environ.get("CDSE_CLIENT_ID"), os.environ.get("CDSE_CLIENT_SECRET")
    return (client_id, secret) if client_id and secret else None


def search(token: str | None, args: argparse.Namespace, supported: list[str]) -> tuple[list[JSON], JSON]:
    end = date.today()
    start = end - timedelta(days=30 * args.months)
    url = cdse.build_search_url(cdse.BARRANQUILLA_BBOX, start.isoformat(), end.isoformat(), args.top)
    products, quota = cdse.search_all(url, token)
    return products, {
        "window": [start.isoformat(), end.isoformat()],
        "summary": cdse.summarize(products, supported),
        "quota_headers_seen": quota,
    }


def password_token() -> str:
    user = cdse.strip_paste_markers(os.environ.get("CDSE_USERNAME") or input("Copernicus account email: "))
    password = cdse.strip_paste_markers(getpass.getpass("Copernicus account password (hidden): "))
    if not user or not password:
        raise ValueError("the email or the password arrived empty: the paste did not reach the prompt, type it by hand")
    print(f"    received: email {len(user)} characters, password {len(password)} characters (values are never shown)")
    try:
        return cdse.get_token_password(user, password)
    finally:
        password = ""  # nosec B105 # clears the variable, it is not a credential


def error_detail(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        body = exc.read()[:300].decode("utf-8", "replace")
        return f" | www-authenticate={exc.headers.get('WWW-Authenticate')} | body={body}"
    return ""


def pick_product(products: list[JSON]) -> JSON | None:
    candidates = [p for p in products if cdse.md5_from_product(p) and p.get("Id") and p.get("Name")]
    return min(
        candidates, key=lambda p: cdse.cloud_cover(p) if cdse.cloud_cover(p) is not None else 100.0, default=None
    )


def download(products: list[JSON], token: str) -> JSON:
    pick = pick_product(products)
    if not pick:
        return {"skipped": "no product with MD5, id and name"}
    print(f"3/3 downloading {pick['Name']} ...")
    dest = ROOT / "data" / "raw" / "probe" / f"{safe_name(pick['Name'])}.zip"
    try:
        got = cdse.download_with_md5(pick["Id"], token, dest)
    except Exception as exc:  # report every failure kind instead of crashing  # noqa: BLE001
        return {"name": pick["Name"], "error": f"{type(exc).__name__}: {exc}{error_detail(exc)}"}
    published = cdse.md5_from_product(pick)
    return {"name": pick["Name"], **got, "published_md5": published, "md5_matches": got["md5"] == published}


def write_report(report: JSON, out: str) -> Path:
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"pr1-{date.today().isoformat()}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def get_search_token(credentials: tuple[str, str] | None) -> str | None:
    if credentials is None:
        print("    skipped: no client credentials, searching without a token")
        return None
    token = cdse.get_token(*credentials)
    print("    ok")
    return token


def download_step(args: argparse.Namespace, products: list[JSON], token: str | None) -> JSON:
    if not args.password_auth and token is None:
        return {"skipped": "a download needs --password-auth when there are no client credentials"}
    try:
        return download(products, password_token() if args.password_auth else str(token))
    except Exception as exc:  # noqa: BLE001
        return {"error": f"login failed: {type(exc).__name__}: {exc}{error_detail(exc)}"}


def main() -> int:
    args = parse_args()
    credentials = read_credentials()
    rules = yaml.safe_load((ROOT / "config/rules/v1.yaml").read_text(encoding="utf-8"))
    report: JSON = {"probe": "PR1", "date": date.today().isoformat(), "bbox_is_approximate": cdse.BARRANQUILLA_BBOX}
    print("1/3 token ...")
    try:
        token = get_search_token(credentials)
        print("2/3 search ...")
        products, found = search(token, args, rules["scene_maze"]["A3"]["params"]["supported"])
    except Exception as exc:  # noqa: BLE001
        print(f"Failed: {type(exc).__name__}: {exc}{error_detail(exc)}")
        return 3
    report.update(found)
    print(json.dumps(found["summary"], indent=2))
    if args.download:
        report["download"] = download_step(args, products, token)
        print(json.dumps(report["download"], indent=2))
    else:
        print("3/3 download skipped (use --download to test one product)")
    print(f"\nReport written to {write_report(report, args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
