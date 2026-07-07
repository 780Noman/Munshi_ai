#!/usr/bin/env python3
"""Replay recorded WhatsApp webhook payloads against a local api (Phase 1 harness).

Usage:
  python scripts/simulate_webhook.py --text "salam, kal 3 bajay haircut?" \
      --from-phone 923005550001 --phone-number-id 111111111111111
  python scripts/simulate_webhook.py --file payloads/booking.json
"""

import argparse
import hashlib
import hmac
import json
import os
import time
import urllib.request

API = os.environ.get("MUNSHI_API", "http://localhost:8000")
SECRET = os.environ.get("META_APP_SECRET", "test-secret")


def make_payload(text: str, from_phone: str, phone_number_id: str,
                 msg_id: str | None = None) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "WABA_ID",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"display_phone_number": "923001234567",
                                 "phone_number_id": phone_number_id},
                    "contacts": [{"profile": {"name": "Test Customer"},
                                  "wa_id": from_phone}],
                    "messages": [{
                        "from": from_phone,
                        "id": msg_id or f"wamid.SIM{int(time.time() * 1000)}",
                        "timestamp": str(int(time.time())),
                        "type": "text",
                        "text": {"body": text},
                    }],
                },
            }],
        }],
    }


def send(payload: dict) -> None:
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        f"{API}/webhooks/whatsapp", data=raw, method="POST",
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
    )
    with urllib.request.urlopen(req) as resp:
        print(resp.status, resp.read().decode())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default="salam")
    ap.add_argument("--from-phone", default="923005550001")
    ap.add_argument("--phone-number-id", default="111111111111111")
    ap.add_argument("--file", help="raw payload JSON file to replay")
    args = ap.parse_args()

    if args.file:
        with open(args.file) as fh:
            send(json.load(fh))
    else:
        send(make_payload(args.text, args.from_phone, args.phone_number_id))
