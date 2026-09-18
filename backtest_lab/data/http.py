"""Minimal HTTP client used only for the one-off data download.

Why the standard library instead of requests: on this machine a local security
product terminates TLS and presents its own root certificate. That root is
installed in the operating system's trust store, but requests validates
against the certifi bundle, which does not contain it, so every HTTPS call
fails with CERTIFICATE_VERIFY_FAILED.

`ssl.create_default_context()` loads the OS trust store (the Windows ROOT store
on Windows, the OpenSSL default paths elsewhere), so the interception is
verified rather than ignored. Verification is never disabled: an unverified
download of the data the whole project rests on would be a strange place to
save five minutes.
"""

from __future__ import annotations

import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "backtest-lab/0.1 (research)"

# Built once; creating an SSL context per request is slow and pointless.
_SSL_CONTEXT = ssl.create_default_context()


def get(
    url: str,
    params: dict | None = None,
    *,
    timeout: int = 60,
    retries: int = 3,
) -> bytes:
    """GET with a small exponential backoff. Raises if every attempt fails."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(
                request, timeout=timeout, context=_SSL_CONTEXT
            ) as response:
                return response.read()
        except Exception as exc:  # network flake, not a data problem
            last = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"failed to fetch {url}: {last}")
