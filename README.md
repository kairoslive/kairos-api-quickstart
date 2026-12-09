# Kairos API Quickstart

[![verify](https://github.com/kairoslive/kairos-api-quickstart/actions/workflows/verify.yml/badge.svg)](https://github.com/kairoslive/kairos-api-quickstart/actions/workflows/verify.yml)
[![docs](https://img.shields.io/badge/docs-docs.kairos.trade-blue)](https://docs.kairos.trade)
[![OpenAPI](https://img.shields.io/badge/OpenAPI-3.1-green)](https://app.kairos.trade/openapi/kairos.json)

Integrate [Kairos](https://kairos.trade) prediction-market execution and data APIs in minutes.

Kairos aggregates **Polymarket**, **Kalshi**, **Predict.fun**, and **Hyperliquid** behind one normalized market-data feed, one data & discovery API, and two execution suites: the **v3 Partner Wallet API (`/v3`)** for non-custodial wallet apps and partners, and the **Trading API (`/orders`)** for API-key bots.

> **Using an AI coding assistant?** Point it at [`AGENTS.md`](AGENTS.md) (`CLAUDE.md` is a symlink) for the compressed API contract, required headers, and day-one gotchas.

---

## Pick your integration

| Integration | Best for | Auth | Start here |
|---|---|---|---|
| **1. v3 Partner Wallet Execution (`/v3`)** | Wallets, frontends, and partner apps executing for end-user wallets (non-custodial, EIP-1193 signing) | `X-Kairos-Partner-Id` + wallet signature (or EIP-712 delegation) | [`docs/v3-partner-journey.md`](docs/v3-partner-journey.md) · [`v3_wallet_order.py`](examples/python/v3_wallet_order.py) · [`v3-wallet-order.ts`](examples/typescript/v3-wallet-order.ts) |
| **2. Trading API (`/orders`)** | Server-side trading bots and custodial accounts | `X-Client-Id` + `X-Api-Key` + `X-Api-Secret` | [`docs/order-lifecycle.md`](docs/order-lifecycle.md) · [`quickstart.py`](examples/python/quickstart.py) · [`quickstart.ts`](examples/typescript/quickstart.ts) |
| **3. Data APIs only** | Market discovery, matched events, orderbooks, candles, trades, trader stats, and live streaming | Anonymous free tier (no key required) | [`docs/data-apis.md`](docs/data-apis.md) · [`data_markets.py`](examples/python/data_markets.py) · [`data-markets.ts`](examples/typescript/data-markets.ts) |

---

## Services & OpenAPI specs

| Service | Production Base URL | Purpose | Auth |
|---|---|---|---|
| **Order Execution & v3 Wallet API** | `https://execution.kairos.trade` | `/v3` partner wallet actions, trade plans, on-chain intents; `/orders` API-key trading; `/exchanges` capabilities | Partner ID / Wallet sig / API key |
| **Market Data** | `https://md.kairos.trade` | Markets, orderbooks, candles, trades, tape, marks, tick sizes, matched markets, resolutions, perps | Anonymous tier |
| **Data API** | `https://data.kairos.trade` | Discover v2, search, trader stats, PnL history, top holders, sports | Anonymous tier |
| **Market Data Stream** | `wss://md.kairos.trade/v1/stream` | Real-time orderbook & trade streaming | Anonymous tier |

Published OpenAPI 3.1 specs (unauthenticated):

```text
https://docs.kairos.trade/openapi/wallet-api.json        # v3 Partner Wallet API (/v3)
https://app.kairos.trade/openapi/kairos.json             # All services bundle
https://app.kairos.trade/openapi/execution.yaml          # Order Execution
https://app.kairos.trade/openapi/market-data-api.yaml    # Market Data
https://app.kairos.trade/openapi/data-api.yaml           # Data API
```

---

## Quick start in 2 minutes

### 1. Try Data APIs right now (no credentials)

```bash
curl -s "https://md.kairos.trade/v1/markets?provider=polymarket&limit=1"
```

### 2. Run the Python examples

Python 3.10+ with pinned dependencies (`requests`, `eth-account`):

```bash
cd examples/python
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Read-only data APIs (no credentials needed)
python data_markets.py

# v3 Partner Wallet Execution (--dry-run checks wallet status + finds a market)
python v3_wallet_order.py --dry-run

# Trading API with API keys (--dry-run finds a market and prints the order)
python quickstart.py --dry-run

# Webhook HMAC-SHA256 signature verification self-test
python verify_webhook.py
```

### 3. Run the TypeScript examples (raw HTTP + `@kairos.trade/sdk`)

Node 20.11+ (`@kairos.trade/sdk`, `tsx`, `typescript`):

```bash
cd examples/typescript
npm install
npm run typecheck

# Read-only data APIs (raw fetch + @kairos.trade/sdk)
npm run data-markets

# v3 Partner Wallet Execution (--dry-run)
npm run v3-wallet -- --dry-run

# Trading API with API keys (--dry-run)
npm run quickstart -- --dry-run

# Webhook verification using @kairos.trade/sdk
npm run verify-webhook
```

Configure credentials in `.env` (copy from [`.env.example`](.env.example)) when running live authenticated examples.

---

## Documentation guides

- [**Authentication**](docs/authentication.md) — API keys (`X-Client-Id` / `X-Api-Key` / `X-Api-Secret`), Partner ID (`X-Kairos-Partner-Id`), EIP-712 Partner Delegations, and SIWE (`login` action).
- [**v3 Partner Order Journey**](docs/v3-partner-journey.md) — End-to-end `/v3` flow: wallet status → setup → quote → sign → submit → track → cancel, plus trade plans and on-chain intents.
- [**Finding Markets & Matched Events**](docs/finding-markets.md) — Market listing, identifier resolution, and cross-venue matched events/markets.
- [**Data APIs**](docs/data-apis.md) — Markets, orderbooks, candles, trades, Discover v2, trader stats, and WebSocket streaming.
- [**Order Lifecycle & Idempotency**](docs/order-lifecycle.md) — `/orders` async lifecycle (`queued` → `live` → terminal), `client_order_id`, cancel fill-verification barrier, and `/v3` action step states.
- [**Errors**](docs/errors.md) — Error response shapes, error codes to branch on, and retry behavior.
- [**Webhooks**](docs/webhooks.md) — Event types, envelope schema, and `Kairos-Signature` HMAC-SHA256 verification.
- [**Rate Limits, Pagination & Price Scales**](docs/rate-limits-pagination-scales.md) — Anonymous vs authenticated tiers, cursor pagination, and `0–1` vs `0–100` price scales.
- [**Venues**](docs/venues/README.md) — Per-venue rules and setup for [Polymarket](docs/venues/polymarket.md), [Kalshi](docs/venues/kalshi.md), [Predict.fun](docs/venues/predictfun.md), and [Hyperliquid](docs/venues/hyperliquid.md).

---

## Contract verification & CI

Every endpoint and schema claim in this repo is verified against the live OpenAPI specs by [`scripts/verify_contract.py`](scripts/verify_contract.py), and all read-only / `--dry-run` examples are exercised by [`scripts/smoke_examples.py`](scripts/smoke_examples.py):

```bash
python3 scripts/verify_contract.py
python3 scripts/smoke_examples.py
```

[`.github/workflows/verify.yml`](.github/workflows/verify.yml) runs both on every push, PR, and daily schedule.

## License

MIT. This is example code, not investment advice. You are responsible for every order your wallet or key places.
