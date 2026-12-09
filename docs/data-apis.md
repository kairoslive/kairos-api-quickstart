# Kairos Data APIs

Kairos exposes two public, anonymous-friendly HTTP data services and a WebSocket stream:

- **Market Data API** (`https://md.kairos.trade`) — normalized markets, orderbooks, candles, trades, tape, marks, tick sizes, matched events/markets, resolutions, and perpetuals.
- **Data API** (`https://data.kairos.trade`) — Discover v2, search, trader stats, PnL history, top holders, and sports.
- **Market Data Stream** (`wss://md.kairos.trade/v1/stream`) — real-time orderbook and trade frames.

No credentials are required on the anonymous free tier.

---

## 1. Markets, Orderbooks & Tick Sizes (`md.kairos.trade`)

| Endpoint | Purpose |
|---|---|
| `GET /v1/markets?provider=polymarket&limit=20` | List active markets for a venue (`polymarket`, `kalshi`, `predictfun`, `hyperliquid`). |
| `GET /v1/markets/{provider}/{market_id}` | Fetch one market's full metadata and outcomes. |
| `POST /v1/markets/batch` | Fetch multiple markets in one call. |
| `GET /v1/markets/{provider}/{market_id}/orderbook` | Current orderbook snapshot. |
| `GET /v1/markets/tick-size` | Live tick size for a market (and `POST /v1/markets/tick-size/batch`). |
| `GET /v1/marks` | Latest mark prices across markets (`0–100` scale). |
| `GET /v1/resolutions` | Market resolution outcomes and status. |

> **503 `cache_cold`:** If a provider's active-market cache is warming up, `GET /v1/markets` returns `503` with `cache_cold`. Retry after a short delay.

---

## 2. Candles & Trades (`md.kairos.trade`)

| Endpoint | Purpose |
|---|---|
| `GET /v1/candles` | Historical OHLCV candles (`0–100` price scale). |
| `POST /v1/candles/batch` | Batch candle lookup. |
| `GET /v1/trades` | Recent trades for a market. |
| `GET /v1/trades/tape` | Exchange-wide trade tape. |
| `GET /v1/trades/metrics` | Volume and trade count metrics. |

---

## 3. Matched Events & Markets (`md.kairos.trade`)

Kairos links equivalent markets across venues (e.g. the same election or macro question on Polymarket and Kalshi):

| Endpoint | Purpose |
|---|---|
| `GET /v1/events` | Paginated list of cross-venue matched events. |
| `GET /v1/events/{event_id}` | Single matched event with linked venue markets. |
| `GET /v1/matched-markets` | List matched markets across venues. |
| `GET /v1/matched-markets/{market_id}` | Look up a market's cross-venue counterparts. |

---

## 4. Discover, Search & Trader Stats (`data.kairos.trade`)

| Endpoint | Purpose |
|---|---|
| `GET /api/markets/discover/v2` | Ranked market discovery feed (also `/breaking`, `/expiring`, `/calendar`, `/ticker`). |
| `GET /search/markets-and-events?q=...` | Full-text search across markets and events (also `/search/markets`, `/search/suggest`). |
| `GET /trader-stats/summary/{wallet_address}` | Trader performance summary. |
| `GET /trader-stats/positions/{wallet_address}` | Open and closed positions with realized P&L. |
| `GET /trader-stats/pnl-history/{wallet_address}` | Historical P&L curve. |
| `GET /trader-stats/trades/{wallet_address}` | Trader's historical fills. |
| `GET /top-holders` | Top outcome token holders for a market. |

---

## 5. Real-Time Streaming (`wss://md.kairos.trade/v1/stream`)

Connect to `wss://md.kairos.trade/v1/stream` to receive live orderbook and trade updates.

With `@kairos.trade/sdk`:

```ts
import { createKairos } from "@kairos.trade/sdk";

const kairos = createKairos();
const stream = kairos.stream();

stream.subscribe({ topic: "orderbook", contracts: [{ provider: "polymarket", market_id: "<id>" }] });
stream.on("frame", (frame) => {
  console.log(frame);
});
```

See the runnable examples: [`examples/python/data_markets.py`](../examples/python/data_markets.py) and [`examples/typescript/data-markets.ts`](../examples/typescript/data-markets.ts).
