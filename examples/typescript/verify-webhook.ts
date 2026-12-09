/**
 * Verify Kairos-Signature HMAC-SHA256 webhook headers (Node.js stdlib `node:crypto`).
 */

import { createHmac, timingSafeEqual } from "node:crypto";

const MAX_BODY_BYTES = 256 * 1024;

export function verifyWebhookSignature(
  rawBody: string | Buffer,
  header: string | null | undefined,
  secret: string,
  toleranceSeconds = 300,
  nowMs = Date.now(),
): boolean {
  if (!header || !secret) return false;
  const body = typeof rawBody === "string" ? Buffer.from(rawBody, "utf8") : rawBody;
  if (body.byteLength > MAX_BODY_BYTES) return false;

  const parts = header.split(",").map((p) => p.trim());
  const times = parts.filter((p) => p.startsWith("t="));
  const sigs = parts.filter((p) => p.startsWith("v1="));
  if (times.length !== 1 || sigs.length !== 1) return false;

  const tsStr = times[0].slice(2);
  const sigHex = sigs[0].slice(3);
  if (!/^[1-9]\d{0,15}$/.test(tsStr) || !/^[0-9a-f]{64}$/i.test(sigHex)) return false;

  if (Math.abs(nowMs / 1000 - Number(tsStr)) > toleranceSeconds) return false;

  const expected = createHmac("sha256", secret)
    .update(Buffer.concat([Buffer.from(`${tsStr}.`, "utf8"), body]))
    .digest();
  const actual = Buffer.from(sigHex, "hex");
  return actual.length === expected.length && timingSafeEqual(actual, expected);
}

async function main(): Promise<void> {
  const secret = process.env.KAIROS_WEBHOOK_SECRET ?? "whsec_example_test_secret";
  const nowSec = Math.floor(Date.now() / 1000);
  const rawBody = JSON.stringify({
    id: "evt_example_001",
    type: "order.filled",
    createdAt: "2026-12-01T12:00:00.000Z",
    orgId: "org_example",
    test: true,
    data: { orderId: "ord_example_001", status: "filled" },
  });

  const sig = createHmac("sha256", secret).update(`${nowSec}.${rawBody}`).digest("hex");
  const header = `t=${nowSec},v1=${sig}`;

  if (!verifyWebhookSignature(rawBody, header, secret, 300, nowSec * 1000)) {
    throw new Error("Valid webhook signature was rejected");
  }
  if (verifyWebhookSignature(`${rawBody} `, header, secret, 300, nowSec * 1000)) {
    throw new Error("Tampered webhook body was accepted");
  }
  if (verifyWebhookSignature(rawBody, header, secret, 300, (nowSec + 600) * 1000)) {
    throw new Error("Expired webhook timestamp was accepted");
  }

  console.log("Webhook signature verification self-test passed.");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
