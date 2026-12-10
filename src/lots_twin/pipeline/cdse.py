"""Thin client for the Copernicus Data Space OData catalogue (probe PR1).

Standard library only. Endpoints come from the CDSE documentation and forum and must be
confirmed on the first real run: the probe reports exactly what it received.
Never logs or returns the token or the credentials. The token only travels to trusted hosts.
"""

import hashlib
import json
import os
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from ..domain.errors import ContractError, InfrastructureError

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"  # noqa: S105  # a public URL, not a credential # nosec B105
ODATA_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
DOWNLOAD_URL = "https://download.dataspace.copernicus.eu/odata/v1/Products"
BARRANQUILLA_BBOX = (-74.90, 10.90, -74.75, 11.05)  # approximate probe box (lon_min, lat_min, lon_max, lat_max)

TRUSTED_SUFFIX = ".dataspace.copernicus.eu"
LOOPBACK = {"127.0.0.1", "localhost"}  # only so tests can talk to a local fake server
PRODUCT_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
FORM = {"Content-Type": "application/x-www-form-urlencoded"}

JSON = dict[str, Any]


def _check_url(url: str) -> None:
    """Only https (or http on loopback) is ever contacted."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOOPBACK):
        return
    raise InfrastructureError(f"refusing to contact {parts.scheme}://{parts.netloc}: only https is allowed")


def _trusted(url: str, origin: str) -> bool:
    """May the Authorization header follow a redirect to url?"""
    target, start = urllib.parse.urlsplit(url), urllib.parse.urlsplit(origin)
    if target.scheme != "https" and target.hostname not in LOOPBACK:
        return False
    return target.netloc == start.netloc or (target.hostname or "").endswith(TRUSTED_SUFFIX)


class _AuthSafeRedirect(urllib.request.HTTPRedirectHandler):
    """urllib keeps the Authorization header on a redirect to any host. This drops it for untrusted hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and not _trusted(newurl, req.full_url):
            new.remove_header("Authorization")
        return new


def _open(request: urllib.request.Request, timeout: int):  # type: ignore[no-untyped-def]
    _check_url(request.full_url)
    return urllib.request.build_opener(_AuthSafeRedirect).open(request, timeout=timeout)


def load_dotenv(path: str | Path) -> None:
    """Read KEY=VALUE lines into os.environ without overriding values already set."""
    file = Path(path)
    if not file.exists():
        return
    for raw in file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        key, sep, value = line.partition("=")
        if line.startswith("#") or not sep or not key.strip():
            continue
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env_file_is_private(path: str | Path) -> bool:
    """True if no other user can read the file (permissions 600 or stricter)."""
    return (Path(path).stat().st_mode & 0o077) == 0


def _token_json(body: dict[str, str], token_url: str) -> dict[str, Any]:
    request = urllib.request.Request(token_url, data=urllib.parse.urlencode(body).encode(), headers=FORM)  # noqa: S310
    with _open(request, 30) as response:
        data = json.loads(response.read())
    if not isinstance(data, dict) or not isinstance(data.get("access_token"), str) or not data["access_token"]:
        raise InfrastructureError("token response has no access_token")
    return data


def _token_request(body: dict[str, str], token_url: str) -> str:
    return str(_token_json(body, token_url)["access_token"])


def get_token(client_id: str, client_secret: str, token_url: str = TOKEN_URL) -> str:
    body = {"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret}
    return _token_request(body, token_url)


def get_token_password(username: str, password: str, token_url: str = TOKEN_URL, client_id: str = "cdse-public") -> str:
    """Token from the account login (public client). Used only if the client-credentials token cannot download."""
    body = {"grant_type": "password", "client_id": client_id, "username": username, "password": password}
    return _token_request(body, token_url)


@dataclass
class LoginSession:
    """A login with the account (public client). The access token lasts minutes, so it is renewed with the refresh
    token before it expires. The password is needed once, at login. Nothing is written to disk."""

    token_url: str = TOKEN_URL
    access: str = ""
    refresh: str = ""
    expires_at: float = 0.0

    def _store(self, data: dict[str, Any]) -> None:
        self.access = str(data["access_token"])
        self.refresh = str(data.get("refresh_token") or self.refresh)
        self.expires_at = time.time() + int(data.get("expires_in", 300))

    def login(self, username: str, password: str) -> None:
        body = {"grant_type": "password", "client_id": "cdse-public", "username": username, "password": password}
        self._store(_token_json(body, self.token_url))

    def token(self) -> str:
        if not self.access:
            raise InfrastructureError("not logged in")
        if time.time() > self.expires_at - 60:
            body = {"grant_type": "refresh_token", "client_id": "cdse-public", "refresh_token": self.refresh}
            self._store(_token_json(body, self.token_url))
        return self.access


def strip_paste_markers(text: str) -> str:
    """Terminals in bracketed-paste mode wrap pasted text in escape codes; remove them."""
    return text.replace("\x1b[200~", "").replace("\x1b[201~", "").replace("^[[200~", "").strip()


def bbox_polygon_wkt(bbox: tuple[float, float, float, float]) -> str:
    x0, y0, x1, y1 = bbox
    return f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))"


def build_search_url(
    bbox: tuple[float, float, float, float], start: str, end: str, top: int = 100, base: str = ODATA_URL
) -> str:
    start, end = date.fromisoformat(start).isoformat(), date.fromisoformat(end).isoformat()  # also validates input
    flt = (
        f"Collection/Name eq 'SENTINEL-2' and contains(Name,'MSIL2A') and "
        f"OData.CSC.Intersects(area=geography'SRID=4326;{bbox_polygon_wkt(bbox)}') and "
        f"ContentDate/Start gt {start}T00:00:00.000Z and ContentDate/Start lt {end}T00:00:00.000Z"
    )
    query = urllib.parse.urlencode(
        {"$filter": flt, "$orderby": "ContentDate/Start desc", "$top": int(top), "$expand": "Attributes"},
        quote_via=urllib.parse.quote,
    )
    return f"{base}?{query}"


def fetch_json(url: str, token: str | None = None) -> tuple[JSON, dict[str, str]]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with _open(urllib.request.Request(url, headers=headers), 60) as response:  # noqa: S310
        data = json.loads(response.read())
        if not isinstance(data, dict):
            raise InfrastructureError("response is not a JSON object")
        return data, dict(response.headers)


def search_all(url: str, token: str | None = None, max_pages: int = 5) -> tuple[list[JSON], dict[str, str]]:
    """Follow @odata.nextLink. Returns (products, quota-related headers).

    Never returns a silently partial result: it raises if pages are left over, if a page is malformed,
    or if the next link points to another host (the token must not follow it).
    """
    first, products, quota = url, [], {}
    for _ in range(max_pages):
        data, headers = fetch_json(url, token)
        if not isinstance(data.get("value"), list):
            raise InfrastructureError("response has no 'value' list: not treating it as zero products")
        products.extend(data["value"])
        quota.update({k: v for k, v in headers.items() if re.search(r"rate|quota|limit", k, re.IGNORECASE)})
        url = data.get("@odata.nextLink") or ""
        if not url:
            return products, quota
        if urllib.parse.urlsplit(url).netloc != urllib.parse.urlsplit(first).netloc:
            raise InfrastructureError("next page is on another host: refusing to send the token there")
    raise InfrastructureError(f"more than {max_pages} pages of results: the list would be partial")


def baseline_from_name(name: str) -> str | None:
    m = re.search(r"_N(\d{2})(\d{2})_", name)
    return f"{m.group(1)}.{m.group(2)}" if m else None


def tile_from_name(name: str) -> str | None:
    m = re.search(r"_T(\d{2}[A-Z]{3})_", name)
    return m.group(1) if m else None


def md5_from_product(product: JSON) -> str | None:
    """The published MD5, lower-cased so it compares with hexdigest()."""
    for c in product.get("Checksum") or []:
        if str(c.get("Algorithm", "")).upper() == "MD5" and c.get("Value"):
            return str(c["Value"]).strip().lower()
    return None


def cloud_cover(product: JSON) -> float | None:
    for a in product.get("Attributes") or []:
        if a.get("Name") == "cloudCover" and a.get("Value") is not None:
            return float(a["Value"])
    return None


def _by_month(products: list[JSON]) -> dict[str, dict[str, int]]:
    months: dict[str, dict[str, int]] = {}
    for p in products:
        month = str(p.get("ContentDate", {}).get("Start", ""))[:7] or "unknown"
        row = months.setdefault(month, {"products": 0, "with_md5": 0})
        row["products"] += 1
        row["with_md5"] += 1 if md5_from_product(p) else 0
    return dict(sorted(months.items()))


def _cloud_histogram(products: list[JSON]) -> dict[str, int]:
    clouds = [c for c in (cloud_cover(p) for p in products) if c is not None]
    hist = Counter(max(0, min(int(c // 10) * 10, 90)) for c in clouds)
    return {f"{k}-{k + 10}": hist[k] for k in sorted(hist)}


def _sizes(products: list[JSON]) -> list[float]:
    return [
        p["ContentLength"]
        for p in products
        if isinstance(p.get("ContentLength"), int | float) and not isinstance(p["ContentLength"], bool)
    ]


def summarize(products: list[JSON], supported_baselines: list[str]) -> JSON:
    """Counts only what was received. Nothing is inferred."""
    baselines = Counter(baseline_from_name(p.get("Name", "")) for p in products)
    sizes = _sizes(products)
    return {
        "products": len(products),
        "with_md5": sum(1 for p in products if md5_from_product(p)),
        "baselines": dict(baselines),
        "baselines_not_in_supported_list": sorted(b or "unparsed" for b in baselines if b not in supported_baselines),
        "tiles": dict(Counter(tile_from_name(p.get("Name", "")) for p in products)),
        "by_month": _by_month(products),
        "scene_cloud_cover_histogram_10pt_bins": _cloud_histogram(products),
        "scene_cloud_cover_note": "scene-level cloudCover, NOT the territory usable_coverage that C3 uses",
        "median_size_mb": round(statistics.median(sizes) / 1e6, 1) if sizes else None,
        "total_size_gb": round(sum(sizes) / 1e9, 1) if sizes else None,
    }


def _stream_to(response: Any, part: Path, chunk: int) -> tuple[int, str]:
    digest, total = hashlib.md5(usedforsecurity=False), 0  # MD5 detects corruption, not tampering
    with part.open("wb") as out:
        while block := response.read(chunk):
            out.write(block)
            digest.update(block)
            total += len(block)
        out.flush()
        os.fsync(out.fileno())
    return total, digest.hexdigest()


def download_with_md5(
    product_id: str, token: str, dest: str | Path, base: str = DOWNLOAD_URL, chunk: int = 1 << 20
) -> JSON:
    """Stream one product to dest and hash it on the way. Returns size, seconds and md5.

    The file is written as '<dest>.part' and renamed only when the size matches what the server announced,
    so a cut connection never leaves something that looks like a finished download.
    """
    if not PRODUCT_ID.fullmatch(product_id):
        raise ContractError(f"unsafe product id: {product_id!r}")
    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(f"{base}({product_id})/$value", headers={"Authorization": f"Bearer {token}"})  # noqa: S310
    started = time.time()
    try:
        with _open(request, 120) as response:
            announced = response.headers.get("Content-Length")
            total, md5 = _stream_to(response, part, chunk)
        if announced is not None and total != int(announced):
            raise InfrastructureError(f"download cut short: {total} of {announced} bytes")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return {"path": str(target), "bytes": total, "seconds": round(time.time() - started, 1), "md5": md5}
