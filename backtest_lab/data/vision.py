"""Access to Binance's public historical data dumps (data.binance.vision).

Why the dumps instead of the paginated REST API:

* The dumps ship a SHA-256 `.CHECKSUM` next to every archive, so the bytes can
  be verified against the exchange's own digest. The REST API offers nothing
  comparable.
* One request per month instead of ~36 paginated requests per year at weight 2
  each, with no rate-limit backoff logic to get subtly wrong.
* A monthly archive is a fixed, closed object. Paginated API responses depend
  on request timing, on the undocumented inclusivity of startTime/endTime, and
  on the 1000-row limit interacting with the requested window.

The REST API is still used, but only as an independent second opinion: see
scripts/verify_against_api.py, which re-fetches a random sample of bars and
compares them with what the dumps claim.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass

from .http import get as http_get

BASE_URL = "https://data.binance.vision/data/spot/monthly/klines"
API_URL = "https://api.binance.com/api/v3/klines"


@dataclass(frozen=True)
class MonthlyDump:
    """One verified monthly archive."""

    symbol: str
    interval: str
    year: int
    month: int
    url: str
    zip_sha256: str
    expected_sha256: str
    csv_text: str
    zip_bytes: int

    @property
    def label(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


def monthly_url(symbol: str, interval: str, year: int, month: int) -> str:
    name = f"{symbol}-{interval}-{year:04d}-{month:02d}.zip"
    return f"{BASE_URL}/{symbol}/{interval}/{name}"


def iter_months(start: str, end: str) -> list[tuple[int, int]]:
    """Inclusive list of (year, month) from 'YYYY-MM' to 'YYYY-MM'."""
    sy, sm = (int(x) for x in start.split("-"))
    ey, em = (int(x) for x in end.split("-"))
    out: list[tuple[int, int]] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _get(url: str, *, timeout: int = 60, retries: int = 3) -> bytes:
    return http_get(url, timeout=timeout, retries=retries)


def fetch_monthly(symbol: str, interval: str, year: int, month: int) -> MonthlyDump:
    """Download one monthly archive and verify it against its own CHECKSUM.

    Verifying the SHA-256 against the published `.CHECKSUM` is a hard
    precondition of the download, not an option and not a flag. A mismatch
    raises and is never downgraded to a warning: the entire argument for
    keeping the data out of the repository is that a third party verifies it
    against the exchange's own digests, and that argument only holds if a
    mismatch stops the download. See tests/test_download_integrity.py.
    """
    url = monthly_url(symbol, interval, year, month)
    zip_bytes = _get(url)
    digest = hashlib.sha256(zip_bytes).hexdigest()

    checksum_text = _get(url + ".CHECKSUM").decode("ascii").strip()
    expected = checksum_text.split()[0].lower()
    if digest != expected:
        raise RuntimeError(
            f"checksum mismatch for {url}: got {digest}, expected {expected}"
        )

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        if len(names) != 1:
            raise RuntimeError(f"{url} contains {len(names)} members, expected 1")
        csv_text = zf.read(names[0]).decode("utf-8")

    return MonthlyDump(
        symbol=symbol,
        interval=interval,
        year=year,
        month=month,
        url=url,
        zip_sha256=digest,
        expected_sha256=expected,
        csv_text=csv_text,
        zip_bytes=len(zip_bytes),
    )


def fetch_api_klines(
    symbol: str, interval: str, start_ms: int, limit: int = 1000
) -> list[list]:
    """Fetch klines from the REST API. Used only for cross-checking the dumps.

    Documented limits as of 2026-09: limit default 500, maximum 1000, request
    weight 2 per call, startTime/endTime in milliseconds.
    """
    if limit > 1000:
        raise ValueError("the documented maximum for limit is 1000")
    payload = http_get(
        API_URL,
        params={"symbol": symbol, "interval": interval,
                "startTime": start_ms, "limit": limit},
        timeout=30,
    )
    return json.loads(payload)
