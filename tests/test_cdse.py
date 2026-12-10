import hashlib
import json
import os
import stat
import threading
import urllib.error
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from lots_twin.domain.errors import ContractError, InfrastructureError
from lots_twin.pipeline import cdse

NAME = "S2B_MSIL2A_20240823T101559_N0511_R065_T32TPT_20240823T133745.SAFE"
PAYLOAD = b"fake product bytes" * 1000
MD5 = "c2e071513d81be7ffc8af3e9315c8d32"


def product(
    name: str = NAME, md5: str | None = MD5, cloud: float = 12.5, month: str = "2024-08", pid: str = "id-1"
) -> dict:
    checksums = [{"Value": md5, "Algorithm": "MD5"}, {"Value": "b3", "Algorithm": "BLAKE3"}] if md5 else []
    return {
        "Id": pid,
        "Name": name,
        "ContentLength": 1_000_000_000,
        "ContentDate": {"Start": f"{month}-23T10:15:59Z"},
        "Checksum": checksums,
        "Attributes": [{"Name": "cloudCover", "Value": cloud}],
    }


# ---------------------------------------------------------------- pure helpers
def test_name_parsers() -> None:
    assert cdse.baseline_from_name(NAME) == "05.11"
    assert cdse.tile_from_name(NAME) == "32TPT"
    assert cdse.baseline_from_name("garbage") is None
    assert cdse.tile_from_name("garbage") is None


def test_md5_is_lowercased_and_absent_when_the_list_is_empty() -> None:
    assert cdse.md5_from_product(product(md5="C2E071513D81BE7FFC8AF3E9315C8D32")) == MD5
    assert cdse.md5_from_product(product(md5=None)) is None
    assert cdse.md5_from_product({"Checksum": [{"Algorithm": "MD5", "Value": ""}]}) is None


def test_cloud_cover_absent_and_present() -> None:
    assert cdse.cloud_cover(product(cloud=7.0)) == 7.0
    assert cdse.cloud_cover({"Attributes": [{"Name": "cloudCover", "Value": None}]}) is None
    assert cdse.cloud_cover({}) is None


def test_summary_counts_only_what_it_received() -> None:
    old_name = "S2A_MSIL2A_20230101T101559_N0509_R065_T18PXR_20230101T133745.SAFE"
    old = product(old_name, md5=None, cloud=80, month="2023-01", pid="id-2")
    s = cdse.summarize([product(), old], ["04.00", "05.00", "05.09", "05.10", "05.11"])
    assert s["products"] == 2
    assert s["with_md5"] == 1
    assert s["baselines"] == {"05.11": 1, "05.09": 1}
    assert s["baselines_not_in_supported_list"] == []
    assert s["by_month"]["2023-01"] == {"products": 1, "with_md5": 0}
    assert s["scene_cloud_cover_histogram_10pt_bins"] == {"10-20": 1, "80-90": 1}
    assert cdse.summarize([old], ["05.11"])["baselines_not_in_supported_list"] == ["05.09"]


def test_summary_median_of_an_even_number_and_clamped_histogram() -> None:
    a, b = product(cloud=130, pid="a"), product(cloud=-5, pid="b")
    a["ContentLength"], b["ContentLength"] = 100_000_000, 300_000_000
    s = cdse.summarize([a, b], [])
    assert s["median_size_mb"] == 200.0
    assert s["scene_cloud_cover_histogram_10pt_bins"] == {"0-10": 1, "90-100": 1}
    assert cdse.summarize([], [])["median_size_mb"] is None


def test_search_url_has_the_filter_parts_and_validates_dates() -> None:
    url = cdse.build_search_url((-74.9, 10.9, -74.75, 11.05), "2025-11-28", "2026-11-28", 50)
    assert "SENTINEL-2" in url
    assert "MSIL2A" in url
    assert "Intersects" in url
    assert "%24top=50" in url
    with pytest.raises(ValueError, match="Invalid isoformat"):
        cdse.build_search_url((0, 0, 1, 1), "2025-01-01' or 1 eq 1", "2026-01-01")


def test_urls_other_than_https_are_refused() -> None:
    for url in ("file:///etc/passwd", "http://example.com/x", "ftp://example.com/x"):
        with pytest.raises(InfrastructureError, match="only https"):
            cdse.fetch_json(url, "tok")


def test_paste_markers_are_removed() -> None:
    assert cdse.strip_paste_markers("\x1b[200~secret\x1b[201~\n") == "secret"
    assert cdse.strip_paste_markers("^[[200~abc") == "abc"


def test_dotenv_does_not_override_and_skips_bad_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / ".env"
    f.write_text("# c\nCDSE_X=from_file\nCDSE_Y='quoted'\n=nokey\njust text\nCDSE_Z=a=b\n")
    monkeypatch.setenv("CDSE_X", "already")
    monkeypatch.delenv("CDSE_Y", raising=False)
    monkeypatch.delenv("CDSE_Z", raising=False)
    cdse.load_dotenv(f)
    assert os.environ["CDSE_X"] == "already"
    assert os.environ["CDSE_Y"] == "quoted"
    assert os.environ["CDSE_Z"] == "a=b"
    assert "" not in os.environ
    cdse.load_dotenv(tmp_path / "missing")  # no file is fine


def test_env_file_permissions(tmp_path: Path) -> None:
    f = tmp_path / ".env"
    f.write_text("A=1")
    f.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert cdse.env_file_is_private(f)
    f.chmod(0o644)
    assert not cdse.env_file_is_private(f)


# ---------------------------------------------------------------- fake servers
@dataclass
class Spy:
    seen: list[str | None] = field(default_factory=list)


class Fake(BaseHTTPRequestHandler):
    spy = Spy()
    other = ""

    def log_message(self, *args: object) -> None:
        pass

    def _json(self, obj: dict, code: int = 200) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-RateLimit-Remaining", "99")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        data = self.rfile.read(int(self.headers["Content-Length"])).decode()
        client = "grant_type=client_credentials" in data and "client_id=me" in data and "client_secret=s3cret" in data
        login = (
            "grant_type=password" in data
            and "client_id=cdse-public" in data
            and "username=u%40x.org" in data
            and "password=p" in data
        )
        refresh = "grant_type=refresh_token" in data and "refresh_token=r1" in data
        if self.path == "/empty-token":
            self._json({"nothing": 1})
        elif refresh:
            self._json({"access_token": "tok", "refresh_token": "r2", "expires_in": 600})
        elif client or login:
            self._json({"access_token": "tok", "refresh_token": "r1", "expires_in": 600})
        else:
            self._json({"error": "bad"}, 401)

    def _bytes(self, body: bytes, announce: int | None = None) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(body) if announce is None else announce))
        self.end_headers()
        self.wfile.write(body)

    def _routes(self) -> dict[str, Callable[[], None]]:
        port = self.server.server_port
        own = f"http://127.0.0.1:{port}"
        return {
            "/odata/Products?page2": lambda: self._json(
                {"value": [product(pid="id-2", name=NAME.replace("T133745", "T133746"))]}
            ),
            "/odata/Products?novalue": lambda: self._json({"error": "something"}),
            "/odata/Products?notjson": lambda: self._json({"value": "no"}),
            "/odata/Products?elsewhere": lambda: self._json({"value": [], "@odata.nextLink": f"{self.other}/capture"}),
            "/odata/Products?endless": lambda: self._json(
                {"value": [], "@odata.nextLink": f"{own}/odata/Products?endless"}
            ),
            "/download/Products(id-1)/$value": lambda: self._bytes(PAYLOAD),
            "/download/Products(id-short)/$value": lambda: self._bytes(PAYLOAD[:100], announce=len(PAYLOAD)),
            "/download/Products(id-same)/$value": lambda: self._redirect(f"{own}/download/Products(id-1)/$value"),
            "/download/Products(id-away)/$value": lambda: self._redirect(f"{self.other}/capture"),
        }

    def do_GET(self) -> None:
        self.spy.seen.append(self.headers.get("Authorization"))
        handler = self._routes().get(self.path)
        if self.path.startswith("/capture"):
            self._bytes(PAYLOAD)
        elif self.headers.get("Authorization") != "Bearer tok":
            self._json({"error": "unauthorized"}, 401)
        elif handler:
            handler()
        elif self.path.startswith("/odata/Products"):
            self._json(
                {
                    "value": [product()],
                    "@odata.nextLink": f"http://127.0.0.1:{self.server.server_port}/odata/Products?page2",
                }
            )
        else:
            self._json({"error": "not found"}, 404)

    def _redirect(self, where: str) -> None:
        self.send_response(302)
        self.send_header("Location", where)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture
def servers(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, str, Spy]]:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    Fake.spy = Spy()
    main, other = ThreadingHTTPServer(("127.0.0.1", 0), Fake), ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    Fake.other = f"http://127.0.0.1:{other.server_port}"
    for s in (main, other):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{main.server_port}", Fake.other, Fake.spy
    main.shutdown()
    other.shutdown()


# ---------------------------------------------------------------- tokens
def test_tokens(servers: tuple[str, str, Spy]) -> None:
    main, _, _ = servers
    assert cdse.get_token("me", "s3cret", f"{main}/token") == "tok"
    assert cdse.get_token_password("u@x.org", "p", f"{main}/token") == "tok"
    with pytest.raises(urllib.error.HTTPError):
        cdse.get_token("me", "wrong", f"{main}/token")
    with pytest.raises(InfrastructureError, match="access_token"):
        cdse.get_token("me", "s3cret", f"{main}/empty-token")


# ---------------------------------------------------------------- search
def search_url(main: str, query: str = "") -> str:
    return f"{main}/odata/Products{query}"


def test_search_follows_pages_and_reports_quota(servers: tuple[str, str, Spy]) -> None:
    main, _, _ = servers
    products, quota = cdse.search_all(search_url(main), "tok")
    assert [p["Id"] for p in products] == ["id-1", "id-2"]
    assert quota


def test_search_without_a_token_is_an_error(servers: tuple[str, str, Spy]) -> None:
    with pytest.raises(urllib.error.HTTPError):
        cdse.fetch_json(search_url(servers[0]))


@pytest.mark.parametrize("query", ["?novalue", "?notjson"])
def test_a_malformed_page_is_never_read_as_zero_products(servers: tuple[str, str, Spy], query: str) -> None:
    with pytest.raises(InfrastructureError, match="value"):
        cdse.search_all(search_url(servers[0], query), "tok")


def test_the_token_never_follows_a_next_link_to_another_host(servers: tuple[str, str, Spy]) -> None:
    main, _, spy = servers
    with pytest.raises(InfrastructureError, match="another host"):
        cdse.search_all(search_url(main, "?elsewhere"), "tok")
    assert spy.seen == ["Bearer tok"]  # only the first request was made, and only to the original host


def test_leftover_pages_are_an_error_not_a_partial_list(servers: tuple[str, str, Spy]) -> None:
    with pytest.raises(InfrastructureError, match="partial"):
        cdse.search_all(search_url(servers[0], "?endless"), "tok", max_pages=3)


# ---------------------------------------------------------------- download
def test_download_matches_the_md5_and_leaves_no_partial_file(servers: tuple[str, str, Spy], tmp_path: Path) -> None:
    main, _, _ = servers
    got = cdse.download_with_md5("id-1", "tok", tmp_path / "p.zip", base=f"{main}/download/Products")
    assert got["md5"] == hashlib.md5(PAYLOAD, usedforsecurity=False).hexdigest()
    assert got["bytes"] == len(PAYLOAD)
    assert sorted(os.listdir(tmp_path)) == ["p.zip"]


def test_a_cut_download_leaves_nothing_that_looks_finished(servers: tuple[str, str, Spy], tmp_path: Path) -> None:
    main, _, _ = servers
    with pytest.raises(InfrastructureError, match="cut short"):
        cdse.download_with_md5("id-short", "tok", tmp_path / "p.zip", base=f"{main}/download/Products")
    assert os.listdir(tmp_path) == []


def test_a_redirect_inside_the_same_host_keeps_the_token(servers: tuple[str, str, Spy], tmp_path: Path) -> None:
    main, _, _ = servers
    got = cdse.download_with_md5("id-same", "tok", tmp_path / "p.zip", base=f"{main}/download/Products")
    assert got["bytes"] == len(PAYLOAD)


def test_a_redirect_to_another_host_drops_the_token(servers: tuple[str, str, Spy], tmp_path: Path) -> None:
    main, _, spy = servers
    cdse.download_with_md5("id-away", "tok", tmp_path / "p.zip", base=f"{main}/download/Products")
    assert spy.seen[-1] is None  # the other host received the request without the Authorization header


@pytest.mark.parametrize("bad", ["../x", "a/b", "a b", "", "x" * 65, "id);drop"])
def test_unsafe_product_ids_are_refused(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ContractError):
        cdse.download_with_md5(bad, "tok", tmp_path / "p.zip")


def test_the_redirect_rules() -> None:
    assert cdse._trusted("https://zipper.dataspace.copernicus.eu/x", "https://download.dataspace.copernicus.eu/y")
    assert not cdse._trusted("https://evil.example.com/x", "https://download.dataspace.copernicus.eu/y")
    assert not cdse._trusted("http://download.dataspace.copernicus.eu/x", "https://download.dataspace.copernicus.eu/y")
    assert not cdse._trusted("https://evildataspace.copernicus.eu.example.com/x", "https://a.dataspace.copernicus.eu/y")


def test_a_login_session_renews_its_token_with_the_refresh_token(servers: tuple[str, str, Spy]) -> None:
    main, _, _ = servers
    session = cdse.LoginSession(token_url=f"{main}/token")
    with pytest.raises(InfrastructureError, match="not logged in"):
        session.token()
    session.login("u@x.org", "p")
    assert session.token() == "tok" and session.refresh == "r1"
    session.expires_at = 0.0  # force the renewal
    assert session.token() == "tok" and session.refresh == "r2"
