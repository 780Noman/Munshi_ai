"""Webhook authenticity: X-Hub-Signature-256 HMAC check (PLAN §4)."""

import hashlib
import hmac

from munshi_shared import get_settings


def verify_meta_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Meta signs the raw request body with the app secret: 'sha256=<hexdigest>'."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        get_settings().meta_app_secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.removeprefix("sha256="))
