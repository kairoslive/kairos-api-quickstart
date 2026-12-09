# AGENTS.md — Kairos API Contract (for LLMs & Engineers)

> `CLAUDE.md` is a symlink to this file. Prefer the live OpenAPI specs (`https://docs.kairos.trade/openapi/wallet-api.json` and `https://app.kairos.trade/openapi/kairos.json`) wherever they disagree with this summary.

## 1. Services & Base URLs

| Service | Production Base URL | Auth |
|---|---|---|
| Order Execution & v3 Wallet API | `https://execution.kairos.trade` | Partner ID / Wallet sig / API key |
| Market Data API | `https://md.kairos.trade` | Public (anonymous free tier) |
| Data API | `https://data.kairos.trade` | Public (anonymous free tier) |
| Market Data Stream | `wss://md.kairos.trade/v1/stream` | Public (anonymous free tier) |

Always send an explicit `User-Agent` header on HTTP requests (default runtime UAs such as `Python-urllib` may be rejected by edge WAFs).

## 2. Two Execution Suites

### A. v3 Partner Wallet Execution (`/v3`, recommended for wallets & partners)
Non-custodial, venue-agnostic wallet execution across `polymarket`, `predictfun`, and `hyperliquid`.
- **Headers**: `X-Kairos-Partner-Id: <partner-id>` (or API key triple server-side). Send `X-Kairos-Wallet-Api: 2` on `/v3` routes such as `/route-quote`. For delegated server-side reads/writes, send `X-Kairos-Delegation` + `X-Kairos-Delegation-Signature` (EIP-712 `Kairos Partner Delegation` v1, chainId 137). For direct wallet reads (`GET /v3/wallets/{address}/orders`, `/positions`), authenticate via `login` action (`Authorization: SIWE <token>`).
- **camelCase only** in `/v3` request bodies — unknown fields (including `snake_case`) are silently ignored.
- **Core flow**:
  1. `GET /v3/wallets/{address}` — check readiness & balances per venue.
  2. `POST /v3/actions` with `{ "wallet": "0x...", "action": { "type": "setup", "venues": ["polymarket"] } }` — one-time venue setup if not ready.
  3. `POST /v3/actions` with `{ "wallet": "0x...", "action": { "type": "order", "market": "polymarket:<market_id>", "outcome": "Yes", "side": "buy", "price": "0.01", "size": "600", "timeInForce": "GTC" } }` — returns a `WalletActionStep` (`status: "needs_signature" | "working" | "done" | "failed"`).
  4. When `status === "needs_signature"`, sign `step.request` (EIP-1193 `eth_signTypedData_v4` or `personal_sign`) and POST `{ "signature": "0x..." }` to `POST /v3/actions/{id}` (on Polymarket `Reserve collateral` steps with `orderRequest`, also pass `orderSignature`).
  5. Poll `GET /v3/actions/{id}` while `status === "working"`.
  6. Cancel via `POST /v3/actions` with `{ "wallet": "0x...", "action": { "type": "cancel", "orderIds": ["..."] } }`.

### B. Trading API with API Keys (`/orders`, custodial server-side)
- **Headers**: ALL THREE required on every request: `X-Client-Id`, `X-Api-Key`, `X-Api-Secret`. A partial set returns `401`.
- **Scopes**: `trade:execute` (submit/cancel/amend), `trade:read` (get/list orders), `position:read` (positions).
- **Core endpoints**:
  - `POST /orders` — returns `200` with `{ order_id, status: "queued" }`. **200 != live.** Poll `GET /orders/{order_id}`.
  - `GET /orders/{order_id}` — statuses: `pending`, `queued`, `executing`, `live`, `partial` (never `partially_filled`), `filled`, `cancelled`, `expired`, `failed`.
  - `POST /orders/{order_id}/cancel` — returns `200` even when `success: false` (`terminal_fill_verification` pending). Poll `GET /orders/{order_id}` to a terminal status.
  - `POST /orders/cancel-batch`, `POST /orders/cancel-all`, `POST /orders/{order_id}/amend` (reprice-only; Kalshi native).
- **OrderSubmitRequest rules**:
  - Required: `exchange_id`, `market_id`, `side`, `kind`, `quantity`.
  - `price` is **required on every order**, including `market` orders (slippage bound).
  - `quantity` and `price` are **decimal strings**, not numbers.
  - Always send `client_order_id` (UUID) for idempotent retries.
  - API-key BUY orders require >= `$5.00` notional (`quantity * price >= 5`).

## 3. Data APIs & Price Scales

- **Market Data (`md.kairos.trade`)**: `GET /v1/markets`, `GET /v1/markets/{provider}/{market_id}/orderbook`, `GET /v1/candles`, `GET /v1/trades`, `GET /v1/trades/tape`, `GET /v1/marks`, `GET /v1/markets/tick-size`, `GET /v1/events`, `GET /v1/matched-markets`, `POST /v1/market-identifiers/resolve`.
- **Data API (`data.kairos.trade`)**: `GET /api/markets/discover/v2`, `GET /search/markets-and-events`, `GET /trader-stats/summary/{wallet}`, `GET /trader-stats/positions/{wallet}`, `GET /trader-stats/pnl-history/{wallet}`.
- **Price scales**: Execution (`/orders`, `/v3`) uses **0–1** decimal strings (e.g. `"0.42"`). Market Data candles/marks use **0–100** (cents/probability points). Never mix them without converting.
- **503 `cache_cold`**: Market listing is warming up; retry shortly.
- **429**: No `Retry-After` or `X-RateLimit-*` headers are promised; use exponential backoff with jitter.

## 4. Supported Venues

| Venue | `min_tick_size` | `max_price` | Settlement | Notes |
|---|---|---|---|---|
| `polymarket` | `0.01` | `1` | USDC | Polygon CTF tokens |
| `kalshi` | `0.01` | `1` | USD | Native amend; `kalshi_offchain` is deprecated alias |
| `predictfun` | `0.001` | `1` | USDT | BSC |
| `hyperliquid` | `0.0001` | none | USDC | HIP-4 side coins in `token_id`; FOK maps to IOC |

## 5. TypeScript SDK

Package: `@kairos.trade/sdk` (`createKairos({ marketDataUrl, dataUrl, execution, wallet, perps })`). Includes `readWebhook` and `verifyWebhookSignature` for `Kairos-Signature` (`t=...,v1=...`) HMAC-SHA256 verification.
