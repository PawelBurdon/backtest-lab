"""Checksum verification is a precondition of the download, not an option.

The whole argument for keeping the data out of the repository is that a third
party can verify it against the exchange's own digests. That argument only
holds if a mismatch stops the download instead of warning about it.
"""

from __future__ import annotations

import hashlib
import io
import zipfile

import pytest

from backtest_lab.data import vision


def _zip_bytes(name: str = "BTCUSDT-1h-2024-03.csv", body: str = "1,2\n") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr(name, body)
    return buffer.getvalue()


def _install_fake_source(monkeypatch, payload: bytes, digest: str) -> None:
    def fake_get(url, *args, **kwargs):
        if url.endswith(".CHECKSUM"):
            return f"{digest}  BTCUSDT-1h-2024-03.zip\n".encode("ascii")
        return payload

    monkeypatch.setattr(vision, "http_get", fake_get)


def test_matching_checksum_is_accepted(monkeypatch):
    payload = _zip_bytes()
    _install_fake_source(monkeypatch, payload, hashlib.sha256(payload).hexdigest())

    dump = vision.fetch_monthly("BTCUSDT", "1h", 2024, 3)
    assert dump.zip_sha256 == dump.expected_sha256
    assert dump.csv_text == "1,2\n"


def test_mismatched_checksum_raises_rather_than_warns(monkeypatch):
    payload = _zip_bytes()
    _install_fake_source(monkeypatch, payload, "0" * 64)

    with pytest.raises(RuntimeError, match="checksum mismatch"):
        vision.fetch_monthly("BTCUSDT", "1h", 2024, 3)


def test_a_single_flipped_byte_is_caught(monkeypatch):
    payload = _zip_bytes()
    honest_digest = hashlib.sha256(payload).hexdigest()
    tampered = bytearray(payload)
    tampered[-1] ^= 0x01
    _install_fake_source(monkeypatch, bytes(tampered), honest_digest)

    with pytest.raises(RuntimeError, match="checksum mismatch"):
        vision.fetch_monthly("BTCUSDT", "1h", 2024, 3)


def test_an_archive_with_more_than_one_member_is_refused(monkeypatch):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.csv", "1\n")
        zf.writestr("b.csv", "2\n")
    payload = buffer.getvalue()
    _install_fake_source(monkeypatch, payload, hashlib.sha256(payload).hexdigest())

    with pytest.raises(RuntimeError, match="contains 2 members"):
        vision.fetch_monthly("BTCUSDT", "1h", 2024, 3)
