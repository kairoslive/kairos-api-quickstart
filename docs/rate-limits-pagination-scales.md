# Rate Limits, Pagination & Price Scales

Three cross-cutting details to build into your client from day one.

---

## 1. Rate Limits

- **Market Data & Data API (anonymous free tier)**: 120 light units/min and 20 heavy units/min, keyed per source IP. Passing an API key unlocks higher tier limits.
- **Order Execution (`/orders`, `/v3`)**: Rate-limited per user / partner.
- **Idempotent retries don't burn slots**: Retrying `POST /orders` with the same `(user, exchange_id, market_id, client_order_id)` returns the existing order without consuming a new submission slot.
- **Handling `429 Too Many Requests`**: Kairos does **not** promise `Retry-After` or `X-RateLimit-*` headers on a `429`. For per-second rate limits, use exponential backoff with jitter (e.g. 250ms, 500ms, 1s, 2s, capped at 10s). If the body carries `code: "PLAN_LIMIT_REACHED"`, your organization has exhausted its plan's monthly order allowance — reads, cancels, closes, and withdrawals still work, but new order placement is blocked until the next month or a plan upgrade (see [`docs/errors.md`](errors.md#429--rate-limited-or-plan_limit_reached)).
- **Handling `503 cache_cold`**: On `md.kairos.trade/v1/markets`, a `503` with `cache_cold` means a provider's active-market cache is warming up. Retry after a few seconds.

---

## 2. Pagination

Paginated endpoints return a `next_cursor` (or `cursor`) token alongside the page items:

- Pass `limit` (e.g. `limit=20` or `limit=100`) and `cursor=<next_cursor>` to fetch subsequent pages.
- Stop when `next_cursor` is `null` / absent or the returned item list is empty.
- Do not assume a fixed page length — always check `next_cursor`.

---

## 3. Price Scales (`0–1` vs `0–100`)

Kairos uses two different price scales depending on the service. **Never pass a Market Data price directly into an Execution order without converting.**

| Service / Endpoint | Scale | Example (42¢) | Type |
|---|---|---|---|
| **Execution (`/orders`, `/v3/actions`)** | `0–1` (dollars per share) | `"0.42"` | Decimal string |
| **Market Data candles & marks (`md.kairos.trade`)** | `0–100` (cents / probability points) | `42` or `42.0` | Number / string |

- **Conversion**: `execution_price = market_data_price / 100`.
- **Tick sizes**: Always round `price` to the venue's `min_tick_size` (e.g. `0.01` on Polymarket/Kalshi, `0.001` on Predict.fun, `0.0001` on Hyperliquid) or query `GET /v1/markets/tick-size`.
- **Minimum notional**: API-key BUY orders on `/orders` require `quantity * price >= $5.00`.
