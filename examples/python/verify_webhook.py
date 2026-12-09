#!/usr/bin/env python3
"""Verify Kairos-Signature HMAC-SHA256 webhook headers (Python stdlib only)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time

MAX_BODY_BYTES = 256 * 1024


def verify_webhook_signature(
    raw_body: bytes,
    header: str | None,
    secret: str,
    tolerance_seconds: int = 300,
    now_seconds: int | None = None,
) -> bool:
    """Verify Kairos-Signature (`t=<unix>,v1=<hex>`) against the exact raw request bytes."""
    if not header or not secret or len(raw_body) > MAX_BODY_BYTES:
        return False

    parts = [p.strip() for p in header.split(",")]
    times = [p[2:] for p in parts if p.startswith("t=")]
    sigs = [p[3:] for p in parts if p.startswith("v1=")]
    if len(times) != 1 or len(sigs) != 1:
        return False

    ts_str, sig_hex = times[0], sigs[0]
    if not ts_str.isdigit() or len(sig_hex) != 64:
        return False

    now = int(time.time()) if now_seconds is None else now_seconds
    if abs(now - int(ts_str)) > tolerance_seconds:
        return False

    payload = f"{ts_str}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig_hex.lower())


def main() -> int:
    secret = os.environ.get("KAIROS_WEBHOOK_SECRET", "whsec_example_test_secret")
    now = int(time.time())
    raw_body = json.dumps(
        {
            "id": "evt_example_001",
            "type": "order.filled",
            "createdAt": "2026-12-01T12:00:00.000Z",
            "orgId": "org_example",
            "test": True,
            "data": {"orderId": "ord_example_001", "status": "filled"},
        },
        separators=(",", ":"),
    ).encode("utf-8")

    sig = hmac.new(secret.encode("utf-8"), f"{now}.".encode("utf-8") + raw_body, hashlib.sha256).hexdigest()
    header = f"t={now},v1={sig}"

    assert verify_webhook_signature(raw_body, header, secret, now_seconds=now), "valid signature rejected"
    assert not verify_webhook_signature(raw_body + b" ", header, secret, now_seconds=now), "tampered body accepted"
    assert not verify_webhook_signature(raw_body, header, secret, now_seconds=now + 600), "expired timestamp accepted"
    print("Webhook signature verification self-test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
