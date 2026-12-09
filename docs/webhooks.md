# Webhooks

Kairos delivers asynchronous event notifications to your HTTPS webhook endpoint with HMAC-SHA256 signatures.

## Event Types

- **Orders & Trades**: `order.created`, `order.partially_filled`, `order.filled`, `order.cancelled`, `order.rejected`, `trade.executed`, `position.settled`
- **CTF On-chain**: `ctf.split`, `ctf.merge`, `ctf.redeem`
- **Wallets & Transfers**: `wallet.created`, `deposit.completed`, `withdrawal.requested`, `withdrawal.completed`, `withdrawal.failed`
- **Partner & Billing**: `fee.accrued`, `payout.sent`, `usage.threshold_reached`

## Envelope Schema

Every webhook POST body is a JSON object (max 256 KiB):

```json
{
  "id": "evt_01J...",
  "type": "order.filled",
  "createdAt": "2026-12-01T12:00:00.000Z",
  "orgId": "org_...",
  "test": false,
  "data": {}
}
```

## Verifying `Kairos-Signature`

Each delivery includes a `Kairos-Signature` header:

```http
Kairos-Signature: t=1733054400,v1=<64-hex-hmac-sha256>
```

To verify:
1. Parse `t` (Unix seconds) and `v1` (64 lowercase hex characters). Reject if either is missing, duplicated, or malformed.
2. Check replay tolerance: reject if `|now_seconds - t| > 300` (5 minutes).
3. Compute `HMAC-SHA256(secret, f"{t}.".encode() + raw_body_bytes)` over the **exact raw request bytes** before JSON parsing.
4. Compare against `v1` using a constant-time comparison (`hmac.compare_digest` in Python, `crypto.subtle.verify` in Node/WebCrypto).

### TypeScript (`@kairos.trade/sdk`)

```ts
import { readWebhook } from "@kairos.trade/sdk";

// rawBody must be the exact bytes received (e.g. Buffer / Uint8Array / raw string)
const event = await readWebhook(
  rawBody,
  request.headers.get("kairos-signature"),
  process.env.KAIROS_WEBHOOK_SECRET!,
);
console.log(event.type, event.id, event.data);
```

### Python (stdlib)

See [`examples/python/verify_webhook.py`](../examples/python/verify_webhook.py) for a complete, runnable stdlib verifier, and [`examples/typescript/verify-webhook.ts`](../examples/typescript/verify-webhook.ts) for the TypeScript SDK version.
