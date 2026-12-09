/**
 * Kairos v3 Partner Wallet Execution quickstart (TypeScript).
 *
 * Shows the raw HTTP /v3 flow (wallet status + market lookup + planned action) and
 * how to wire @kairos.trade/sdk's `createKairos({ wallet })` with an EIP-1193 provider.
 *
 * Run `npm run v3-wallet -- --dry-run` for a read-only check.
 */

import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { randomUUID } from "node:crypto";
import { createKairos, type Eip1193Provider } from "@kairos.trade/sdk";

const EXECUTION_URL = (process.env.KAIROS_EXECUTION_URL ?? "https://execution.kairos.trade").replace(/\/$/, "");
const MARKET_DATA_URL = (process.env.KAIROS_MARKET_DATA_URL ?? "https://md.kairos.trade").replace(/\/$/, "");
const USER_AGENT = "kairos-api-quickstart/1.0";

function loadDotenv(): void {
  for (const candidate of [resolve(process.cwd(), ".env"), resolve(import.meta.dirname, "../../.env")]) {
    if (!existsSync(candidate)) continue;
    for (const line of readFileSync(candidate, "utf8").split("\n")) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) continue;
      const idx = trimmed.indexOf("=");
      const key = trimmed.slice(0, idx).trim();
      const val = trimmed.slice(idx + 1).trim().replace(/^['"]|['"]$/g, "");
      if (process.env[key] === undefined) process.env[key] = val;
    }
    return;
  }
}

async function main(): Promise<void> {
  loadDotenv();
  const dryRun = process.argv.includes("--dry-run");
  const partnerId = process.env.KAIROS_PARTNER_ID?.trim() ?? "";
  const walletAddress = process.env.KAIROS_WALLET_ADDRESS?.trim() ?? "";

  console.log(`1. Finding an active polymarket market (${MARKET_DATA_URL}/v1/markets) ...`);
  const resp = await fetch(`${MARKET_DATA_URL}/v1/markets?provider=polymarket&limit=20`, {
    headers: { "User-Agent": USER_AGENT },
  });
  if (!resp.ok) throw new Error(`market lookup failed: HTTP ${resp.status}`);
  const data = (await resp.json()) as {
    markets?: Array<{ market_id: string; condition_id?: string; title?: string; outcomes?: Array<{ outcome: string; normalized_outcome?: string }> }>;
  };

  const market = (data.markets ?? []).find((m) =>
    (m.outcomes ?? []).some((o) => (o.normalized_outcome ?? o.outcome).toLowerCase() === "yes"),
  );
  if (!market) throw new Error("No active polymarket market with a Yes outcome found");

  const marketRef = `polymarket:${market.condition_id ?? market.market_id}`;
  console.log(`   ${market.title ?? market.market_id}`);
  console.log(`   market=${marketRef}`);

  const plannedAction = {
    type: "order",
    market: marketRef,
    outcome: "Yes",
    side: "buy",
    price: "0.01",
    size: "600",
    timeInForce: "GTC",
    clientOrderId: randomUUID(),
  };
  console.log(`\n2. Planned /v3 order action:\n   ${JSON.stringify(plannedAction)}`);

  if (partnerId && walletAddress) {
    console.log(`\n3. Checking /v3 wallet status for ${walletAddress} ...`);
    const statusResp = await fetch(`${EXECUTION_URL}/v3/wallets/${walletAddress}`, {
      headers: { "X-Kairos-Partner-Id": partnerId, "User-Agent": USER_AGENT },
    });
    if (!statusResp.ok) throw new Error(`wallet status failed: HTTP ${statusResp.status}`);
    const status = (await statusResp.json()) as { venues?: Record<string, unknown> };
    console.log(`   venues=${Object.keys(status.venues ?? {}).join(", ")}`);
  } else {
    console.log("\n   (Set KAIROS_PARTNER_ID and KAIROS_WALLET_ADDRESS to also check GET /v3/wallets/{address}.)");
  }

  if (dryRun) {
    console.log("\n--dry-run: stopping before signing/submission.");
    return;
  }

  // In a browser or wallet host, pass your EIP-1193 provider (e.g. window.ethereum) to createKairos:
  const provider: Eip1193Provider | undefined = undefined;
  if (!provider) {
    console.log("\nPass an EIP-1193 provider (e.g. window.ethereum or a viem wallet client) to execute:");
    console.log("  const kairos = createKairos({ wallet: { baseUrl, partnerId, provider } });");
    console.log("  const placed = await kairos.wallet.order({ market, outcome: 'Yes', side: 'buy', price: '0.01', size: '600' });");
    void createKairos;
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
