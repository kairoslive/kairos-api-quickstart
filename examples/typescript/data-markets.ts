/**
 * Kairos Data APIs quickstart (read-only, no credentials required).
 *
 * Shows both raw HTTP (fetch) and the official @kairos.trade/sdk client.
 */

import { createKairos } from "@kairos.trade/sdk";

const IS_STAGING = (process.env.KAIROS_ENV ?? "").trim().toLowerCase() === "staging";
const MARKET_DATA_URL = (
  process.env.KAIROS_MARKET_DATA_URL ??
  (IS_STAGING ? "https://staging-md.kairos.trade" : "https://md.kairos.trade")
).replace(/\/$/, "");
const DATA_URL = (
  process.env.KAIROS_DATA_URL ??
  (IS_STAGING ? "https://staging-data.kairos.trade" : "https://data.kairos.trade")
).replace(/\/$/, "");
const HEADERS = { "User-Agent": "kairos-api-quickstart/1.0" };

async function main(): Promise<void> {
  // 1. Official SDK: Market Data + Data API
  const kairos = createKairos({ marketDataUrl: MARKET_DATA_URL, dataUrl: DATA_URL });

  console.log(`1. Active Polymarket markets via @kairos.trade/sdk (${MARKET_DATA_URL}/v1/markets)`);
  const page = await kairos.markets.list("polymarket", { limit: 3 });
  for (const m of page.markets.slice(0, 3)) {
    console.log(`   - ${m.market_id}: ${m.title}`);
  }

  // 2. Raw HTTP: Cross-venue matched events
  console.log(`\n2. Cross-venue matched events via fetch (${MARKET_DATA_URL}/v1/events)`);
  const evResp = await fetch(`${MARKET_DATA_URL}/v1/events?limit=3`, { headers: HEADERS });
  if (!evResp.ok) throw new Error(`events failed: HTTP ${evResp.status}`);
  const evData = (await evResp.json()) as { events?: Array<{ event_id?: string; id?: string; title?: string }> };
  for (const ev of (evData.events ?? []).slice(0, 3)) {
    console.log(`   - ${ev.event_id ?? ev.id}: ${ev.title}`);
  }

  // 3. Raw HTTP: Discover v2 on data.kairos.trade
  console.log(`\n3. Discover v2 via fetch (${DATA_URL}/api/markets/discover/v2)`);
  const discResp = await fetch(`${DATA_URL}/api/markets/discover/v2?limit=3`, { headers: HEADERS });
  if (!discResp.ok) throw new Error(`discover failed: HTTP ${discResp.status}`);
  const discData = (await discResp.json()) as { markets?: unknown[]; items?: unknown[]; events?: unknown[] };
  const count = (discData.markets ?? discData.items ?? discData.events ?? []).length;
  console.log(`   returned ${count} items`);

  console.log("\nDone.");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
