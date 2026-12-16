"""Serve viz/ with HTTP Range support, which PMTiles needs (decision 0014). Local, read-only.

Usage (repo root): python scripts/serve_viz.py [PORT]
The stock `python3 -m http.server` ignores the Range header, so PMTiles cannot read its
byte ranges and the map stays empty.
"""

import http.server
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIZ = ROOT / "viz"
RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def parse_range(header: str, size: int) -> tuple[int, int] | None:
    """(start, end) inclusive for a single `bytes=a-b` range, clipped to the file; None if absent or unsatisfiable."""
    match = RANGE.match(header.strip())
    if match is None:
        return None
    first, last = match.group(1), match.group(2)
    if first == "" and last == "":
        return None
    if first == "":
        suffix = int(last)
        start, end = max(size - suffix, 0), size - 1
    else:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
    if start > end or start >= size:
        return None
    return start, end


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(VIZ), **kwargs)

    def send_head(self):
        header = self.headers.get("Range")
        path = self.translate_path(self.path)
        if header is None or not Path(path).is_file():
            return super().send_head()
        size = Path(path).stat().st_size
        span = parse_range(header, size)
        if span is None:
            self.send_error(416, "Requested Range Not Satisfiable")
            return None
        start, end = span
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        handle = open(path, "rb")  # noqa: SIM115  # closed in copyfile's caller below
        handle.seek(start)
        self._range = (handle, end - start + 1)
        return handle

    def copyfile(self, source, outputfile):
        handle, remaining = getattr(self, "_range", (source, None))
        if remaining is None:
            return super().copyfile(source, outputfile)
        try:
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                outputfile.write(chunk)
                remaining -= len(chunk)
        finally:
            handle.close()


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    if not VIZ.is_dir():
        print("missing viz/ folder")
        return 2
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), RangeHandler) as httpd:
        print(f"Serving {VIZ} with Range support at http://localhost:{port}")
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
