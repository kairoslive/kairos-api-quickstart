# Finding Markets & Matched Events

Before placing an order on `/v3` or `/orders`, you need the venue's `market_id` and outcome identifier (`outcome` name for `/v3`, `token_id` + `outcome` for `/orders`).

## 1. List Active Markets

```http
GET https://md.kairos.trade/v1/markets?provider=polymarket&limit=20
```

Valid `provider` values: `polymarket`, `kalshi`, `predictfun`, `hyperliquid`.

Each market includes:
- `market_id` — the venue market identifier.
- `title` — human-readable question.
- `outcomes[]` — array of outcomes, each with `outcome`, `normalized_outcome` (`"yes"` / `"no"`), and `token_id`.

For `/v3/actions`, format the market reference as `"<provider>:<market_id>"` (e.g. `"polymarket:0x..."` or `"predictfun:1027194"`).

## 2. Resolve Identifiers Across Formats

If you have a URL, slug, condition ID, or ticker and need the normalized Kairos market record:

```http
POST https://md.kairos.trade/v1/market-identifiers/resolve
Content-Type: application/json

{ "identifiers": ["polymarket:<condition_id_or_slug>"] }
```

## 3. Matched Events & Cross-Venue Markets

To find the same real-world event across multiple venues (for price comparison or `/v3` routed orders):

- `GET https://md.kairos.trade/v1/events?limit=20` — list cross-venue matched events.
- `GET https://md.kairos.trade/v1/events/{event_id}` — full event detail with linked venue markets.
- `GET https://md.kairos.trade/v1/matched-markets` — list matched markets across venues.
- `GET https://md.kairos.trade/v1/matched-markets/{market_id}` — find all venue counterparts for one market.

## 4. Search & Discovery (`data.kairos.trade`)

For user-facing search bars or ranked feeds:
- `GET https://data.kairos.trade/api/markets/discover/v2` — ranked discovery feed.
- `GET https://data.kairos.trade/search/markets-and-events?q=bitcoin` — full-text search.

See [`docs/data-apis.md`](data-apis.md) for the full Data API surface.
