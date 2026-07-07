"""HMAC signature verification + 24h/72h window edge math (time-freeze)."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from munshi_api.security import verify_meta_signature
from munshi_api.windows import csw_open, fep_open

SECRET = "test-secret"


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_accepted() -> None:
    body = b'{"entry": []}'
    assert verify_meta_signature(body, _sign(body))


def test_bad_signature_rejected() -> None:
    body = b'{"entry": []}'
    assert not verify_meta_signature(body, "sha256=deadbeef")
    assert not verify_meta_signature(body, None)
    assert not verify_meta_signature(body, "md5=abc")
    tampered = b'{"entry": ["x"]}'
    assert not verify_meta_signature(tampered, _sign(body))


def test_csw_boundary_exact_24h() -> None:
    now = datetime(2026, 7, 7, 12, 0, tzinfo=UTC)
    expires = now + timedelta(hours=24)
    assert csw_open(expires, now)                                  # window just opened
    assert csw_open(expires, now + timedelta(hours=23, minutes=59))
    assert not csw_open(expires, now + timedelta(hours=24))        # exact boundary: closed
    assert not csw_open(None, now)


def test_fep_72h() -> None:
    now = datetime(2026, 7, 7, 12, 0, tzinfo=UTC)
    expires = now + timedelta(hours=72)
    assert fep_open(expires, now + timedelta(hours=71, minutes=59))
    assert not fep_open(expires, now + timedelta(hours=72))
    assert not fep_open(None, now)
