/**
 * Kairos v3 Partner Wallet Execution quickstart (TypeScript).
 *
 * Uses @kairos.trade/sdk (`createKairos({ wallet })`) with an EIP-1193 provider
 * (built from KAIROS_WALLET_PRIVATE_KEY via viem for local CLI runs; in a browser
 * pass `window.ethereum` or your wallet adapter directly).
 *
 * Flow:
 *   1. Find an active market (staging-md when KAIROS_ENV=staging)
 *   2. Check wallet status:    kairos.wallet.status(address)
 *   3. Setup venue if needed:  kairos.wallet.setup(address, { venue })
 *   4. Sign in with SIWE:      kairos.wallet.login(address)
 *   5. Preview route-quote:    POST /v3/wallets/{address}/route-quote (raw HTTP; SDK 0.5.0)
 *   6. Submit resting order:   kairos.wallet.order(address, ...)
 *   7. Read order back:        kairos.wallet.orders(address, { open: true })
 *   8. Cancel & confirm:       kairos.wallet.cancel(address, [orderId])
 *
 * Run `npm run v3-wallet -- --dry-run` for a read-only check.
 */

import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { randomUUID } from "node:crypto";
import { createKairos, type Eip1193Provider, type FetchLike, type MarketRef } from "@kairos.trade/sdk";
import { privateKeyToAccount } from "viem/accounts";

const USER_AGENT = "kairos-api-quickstart/1.0";
// 5 shares at $0.01 = $0.05 notional: meets Polymarket's 5-share minimum while staying unmarketable.
const DEFAULT_PRICE = "0.01";
const DEFAULT_SIZE = "5";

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

function resolveUrls(): { executionUrl: string; marketDataUrl: string } {
  const staging = (process.env.KAIROS_ENV ?? "").trim().toLowerCase() === "staging";
  const executionUrl = (
    process.env.KAIROS_EXECUTION_URL ??
    (staging ? "https://staging-execution.kairos.trade" : "https://execution.kairos.trade")
  ).replace(/\/$/, "");
  const marketDataUrl = (
    process.env.KAIROS_MARKET_DATA_URL ??
    (staging ? "https://staging-md.kairos.trade" : "https://md.kairos.trade")
  ).replace(/\/$/, "");
  return { executionUrl, marketDataUrl };
}

/** Wrap a local private key as an EIP-1193 provider for CLI examples. */
function localEip1193Provider(privateKey: string): { address: string; provider: Eip1193Provider } {
  const hex = (privateKey.startsWith("0x") ? privateKey : `0x${privateKey}`) as `0x${string}`;
  const account = privateKeyToAccount(hex);
  const provider: Eip1193Provider = {
    async request({ method, params }: { method: string; params?: unknown[] }) {
      const list = params ?? [];
      if (method === "eth_accounts" || method === "eth_requestAccounts") {
        return [account.address];
      }
      if (method === "eth_chainId") {
        return "0x89";
      }
      if (method === "wallet_switchEthereumChain" || method === "wallet_addEthereumChain") {
        return null;
      }
      if (method === "personal_sign") {
        const msg = String(list[0] ?? "");
        const message = msg.startsWith("0x") ? { raw: msg as `0x${string}` } : msg;
        return account.signMessage({ message });
      }
      if (method === "eth_signTypedData_v4") {
        const raw = list[1];
        const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
        return account.signTypedData({
          domain: parsed.domain,
          types: parsed.types,
          primaryType: parsed.primaryType,
          message: parsed.message,
        });
      }
      throw new Error(`Unsupported EIP-1193 method in local example: ${method}`);
    },
  };
  return { address: account.address, provider };
}

async function pickMarket(
  marketDataUrl: string,
  provider: string,
): Promise<{ marketRef: MarketRef; outcome: string; title: string }> {
  // Prefer live cross-venue events so both /route-quote and direct /v3 orders work.
  const evResp = await fetch(`${marketDataUrl}/v1/events?limit=10`, { headers: { "User-Agent": USER_AGENT } });
  if (evResp.ok) {
    const evData = (await evResp.json()) as {
      events?: Array<{
        title?: string;
        markets?: Array<{
          title?: string;
          outcomes?: Record<string, string>;
          venues?: Array<{ exchange_id?: string; market_id?: string }>;
        }>;
      }>;
    };
    for (const ev of evData.events ?? []) {
      for (const m of ev.markets ?? []) {
        const outcome = m.outcomes?.yes;
        if (!outcome) continue;
        const venue = (m.venues ?? []).find((v) => v.exchange_id === provider && v.market_id);
        if (venue?.market_id) {
          return {
            marketRef: `${provider}:${venue.market_id}` as MarketRef,
            outcome,
            title: m.title ?? ev.title ?? venue.market_id,
          };
        }
      }
    }
  }

  const resp = await fetch(`${marketDataUrl}/v1/markets?provider=${encodeURIComponent(provider)}&limit=20`, {
    headers: { "User-Agent": USER_AGENT },
  });
  if (!resp.ok) throw new Error(`market lookup failed: HTTP ${resp.status}`);
  const data = (await resp.json()) as {
    markets?: Array<{
      market_id: string;
      condition_id?: string;
      title?: string;
      outcomes?: Array<{ outcome: string; normalized_outcome?: string }>;
    }>;
  };
  const market = (data.markets ?? []).find((m) =>
    (m.outcomes ?? []).some((o) => (o.normalized_outcome ?? o.outcome).toLowerCase() === "yes"),
  );
  if (!market) throw new Error(`No active ${provider} market with a Yes outcome found`);
  return {
    marketRef: `${provider}:${market.condition_id ?? market.market_id}` as MarketRef,
    outcome: "Yes",
    title: market.title ?? market.market_id,
  };
}

const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));

async function main(): Promise<void> {
  loadDotenv();
  const { executionUrl, marketDataUrl } = resolveUrls();
  const dryRun = process.argv.includes("--dry-run");
  const partnerId = process.env.KAIROS_PARTNER_ID?.trim() ?? "";
  const privateKey = process.env.KAIROS_WALLET_PRIVATE_KEY?.trim() ?? "";
  const walletAddress = process.env.KAIROS_WALLET_ADDRESS?.trim() ?? "";

  console.log(`1. Finding an active polymarket market (${marketDataUrl}) ...`);
  const { marketRef, outcome, title } = await pickMarket(marketDataUrl, "polymarket");
  console.log(`   ${title}`);
  console.log(`   market=${marketRef} outcome=${outcome}`);

  const clientOrderId = randomUUID();
  const plannedAction = {
    type: "order",
    market: marketRef,
    outcome,
    side: "buy" as const,
    price: DEFAULT_PRICE,
    size: DEFAULT_SIZE,
    timeInForce: "GTC" as const,
    clientOrderId,
  };
  console.log(`\n2. Planned /v3 order action:\n   ${JSON.stringify(plannedAction)}`);

  if (dryRun) {
    if (partnerId && walletAddress) {
      console.log(`\n3. Checking /v3 wallet status (${executionUrl}) ...`);
      const statusResp = await fetch(`${executionUrl}/v3/wallets/${walletAddress}`, {
        headers: { "X-Kairos-Partner-Id": partnerId, "User-Agent": USER_AGENT },
      });
      if (!statusResp.ok) throw new Error(`wallet status failed: HTTP ${statusResp.status}`);
      const status = (await statusResp.json()) as { venues?: Record<string, unknown> };
      console.log(`   venues=${Object.keys(status.venues ?? {}).join(", ")}`);
    } else {
      console.log("\n--dry-run: set KAIROS_PARTNER_ID and KAIROS_WALLET_ADDRESS to also check GET /v3/wallets/{address}.");
    }
    return;
  }

  if (!partnerId || !privateKey) {
    throw new Error("Missing KAIROS_PARTNER_ID or KAIROS_WALLET_PRIVATE_KEY in environment/.env.");
  }

  const { address, provider } = localEip1193Provider(privateKey);
  const fetchWithUa: FetchLike = (url, init) => {
    const headers = new Headers(init?.headers);
    if (!headers.has("User-Agent")) headers.set("User-Agent", USER_AGENT);
    return fetch(url, { ...init, headers });
  };

  const kairos = createKairos({
    fetch: fetchWithUa,
    marketDataUrl,
    wallet: {
      baseUrl: executionUrl,
      partnerId,
      provider,
      onStep: (step) => console.log(`   action=${step.id} status=${step.status} desc=${step.description ?? ""}`),
    },
  });
  const wallet = kairos.wallet!;

  console.log(`\n3. Checking wallet readiness (${executionUrl}) ...`);
  const status = await wallet.status(address);
  const venues = status.venues ?? {};
  const polyReady = venues.polymarket?.ready ?? false;
  console.log(`   venues=${Object.keys(venues).join(", ")} polymarket_ready=${polyReady}`);

  if (!polyReady) {
    console.log("\n3b. Running /v3 setup for polymarket ...");
    await wallet.setup(address, { venues: ["polymarket"] });
  }

  console.log("\n4. Signing in with SIWE ...");
  const creds = await wallet.login(address);
  console.log("   SIWE session established.");

  console.log("\n5. Previewing /v3 route-quote (read-only) ...");
  const quoteResp = await fetch(`${executionUrl}/v3/wallets/${address}/route-quote`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Kairos-Partner-Id": partnerId,
      "X-Kairos-Wallet-Api": "2",
      Authorization: `SIWE ${creds.token}`,
      "User-Agent": USER_AGENT,
    },
    body: JSON.stringify({ market: marketRef, outcome, size: DEFAULT_SIZE, maxPrice: "0.99" }),
  });
  if (quoteResp.ok) {
    const q = (await quoteResp.json()) as { planned?: string; unfilled?: string; legs?: unknown[] };
    console.log(`   planned=${q.planned} unfilled=${q.unfilled} legs=${(q.legs ?? []).length}`);
  } else {
    console.log(`   route-quote HTTP ${quoteResp.status}: ${(await quoteResp.text()).slice(0, 160)}`);
  }

  let orderId: string | undefined;
  try {
    console.log("\n6. Submitting /v3 order via @kairos.trade/sdk ...");
    const placed = await wallet.order(address, {
      market: marketRef,
      outcome,
      side: "buy",
      price: DEFAULT_PRICE,
      size: DEFAULT_SIZE,
      timeInForce: "GTC",
      clientOrderId,
    });
    orderId = placed.orderId;
    console.log(`   placed order_id=${orderId}`);

    if (orderId) {
      console.log("\n7. Reading order back via kairos.wallet.orders(...) ...");
      const openOrders = await wallet.orders(address, { open: true, limit: 20 });
      const matched = openOrders.some((o) => o.orderId === orderId);
      console.log(`   open_orders=${openOrders.length} matched=${matched ? "yes" : "no"}`);
    }
  } finally {
    if (orderId) {
      console.log("\n8. Cancelling resting order ...");
      await wallet.cancel(address, [orderId]);
      let stillOpen = true;
      for (let i = 0; i < 10; i++) {
        const after = await wallet.orders(address, { open: true, limit: 20 });
        stillOpen = after.some((o) => o.orderId === orderId);
        if (!stillOpen) break;
        await sleep(1500);
      }
      console.log(`   cancelled confirmed (still_open=${stillOpen}).`);
    }
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
