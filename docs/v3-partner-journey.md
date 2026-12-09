# v3 Partner Wallet Execution Journey (`/v3`)

The **Kairos v3 Partner Wallet API** (`https://execution.kairos.trade/v3/*`) lets wallets, frontends, and partner applications execute trades on behalf of end-user wallets across **Polymarket**, **Predict.fun**, and **Hyperliquid** without taking custody of user keys.

Kairos prepares the exact EIP-1193 signing requests (`eth_signTypedData_v4`, `personal_sign`, or `wallet_sendCalls`), the user's wallet signs them, and Kairos routes and reconciles the order.

> **Important:** All `/v3` request bodies use **camelCase** (`timeInForce`, `postOnly`, `clientOrderId`, `orderSignature`). Unknown fields, including `snake_case` spellings, are silently ignored.

---

## Headers

Send your partner identifier on every `/v3` request:

```http
X-Kairos-Partner-Id: <your-partner-id>
Content-Type: application/json
User-Agent: my-wallet-app/1.0
```

For reading private wallet state (`GET /v3/wallets/{address}/orders`, `GET /v3/wallets/{address}/positions`) and previewing routes (`POST /v3/wallets/{address}/route-quote`), also authenticate the wallet via either:
- **SIWE session (`login` action)** → `Authorization: SIWE <token>`, or
- **EIP-712 Partner Delegation** → `X-Kairos-Delegation` + `X-Kairos-Delegation-Signature` (see [`docs/authentication.md`](authentication.md)).

When testing against staging, set `KAIROS_ENV=staging` so all examples point consistently at `staging-execution.kairos.trade`, `staging-md.kairos.trade`, and `staging-data.kairos.trade`.

---

## End-to-End Flow

```text
1. Check wallet status   GET  /v3/wallets/{address}
2. Setup venue (1x)      POST /v3/actions            { type: "setup", venues: [...] }
3. Optional route quote  POST /v3/wallets/{address}/route-quote
4. Start order action    POST /v3/actions            { type: "order", ... }
5. Sign & answer steps   POST /v3/actions/{id}       { signature: "0x..." }
6. Poll until done       GET  /v3/actions/{id}
7. List / track orders   GET  /v3/wallets/{address}/orders
8. Cancel order          POST /v3/actions            { type: "cancel", orderIds: [...] }
```

---

### Step 1 — Check wallet readiness & balances

```http
GET https://execution.kairos.trade/v3/wallets/0xYourWalletAddress
X-Kairos-Partner-Id: <your-partner-id>
```

Returns per-venue readiness (`ready`, missing approvals/credentials) and collateral balances. If a venue is not `ready`, run a `setup` action first.

### Step 2 — One-time venue setup

```http
POST https://execution.kairos.trade/v3/actions
X-Kairos-Partner-Id: <your-partner-id>
Content-Type: application/json

{
  "wallet": "0xYourWalletAddress",
  "action": {
    "type": "setup",
    "venues": ["polymarket"]
  }
}
```

Handle the returned `WalletActionStep` loop (Steps 5–6 below) until `status === "done"`.

### Step 3 — (Optional) Quote a cross-venue route

To preview a buy split across linked venues before placing a `routedOrder`:

```http
POST https://execution.kairos.trade/v3/wallets/0xYourWalletAddress/route-quote
X-Kairos-Partner-Id: <your-partner-id>
X-Kairos-Wallet-Api: 2
Authorization: SIWE <token>
Content-Type: application/json

{
  "market": "polymarket:<market_id>",
  "outcome": "Yes",
  "size": "100"
}
```

### Step 4 — Start an order action

Pass the market as `"<venue>:<market_id>"` (e.g. `"polymarket:0x..."`, `"predictfun:1027194"`, `"hyperliquid:11422"`), with `price` and `size` as decimal strings on the `0–1` scale:

```http
POST https://execution.kairos.trade/v3/actions
X-Kairos-Partner-Id: <your-partner-id>
Content-Type: application/json

{
  "wallet": "0xYourWalletAddress",
  "action": {
    "type": "order",
    "market": "polymarket:<market_id>",
    "outcome": "Yes",
    "side": "buy",
    "price": "0.01",
    "size": "600",
    "timeInForce": "GTC",
    "clientOrderId": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

Every `/v3/actions` response is a `WalletActionStep`:

```json
{
  "id": "action-uuid",
  "type": "order",
  "status": "needs_signature",
  "description": "Sign order",
  "chainId": 137,
  "venue": "polymarket",
  "request": {
    "method": "eth_signTypedData_v4",
    "params": ["0xYourWalletAddress", "{\"types\":...}"]
  },
  "result": null,
  "error": null
}
```

### Step 5 — Sign & submit the step answer

While `step.status === "needs_signature"`:
1. Execute `step.request` with the user's EIP-1193 provider (e.g. `provider.request(step.request)` in the browser, or `eth_account` in Python for local testing).
2. If `step.orderRequest` is also present (Polymarket `Reserve collateral` step), sign `step.orderRequest` as well and send both `signature` and `orderSignature` in one call.
3. Submit the answer:

```http
POST https://execution.kairos.trade/v3/actions/{id}
X-Kairos-Partner-Id: <your-partner-id>
Content-Type: application/json

{
  "signature": "0x..."
}
```

For `wallet_sendCalls` steps, send `{ "result": <walletReturnValueOrTxHashes> }` instead of `signature`.

### Step 6 — Poll while `working`

When `step.status === "working"`, poll `GET /v3/actions/{id}` (e.g. every 1s) until `status` becomes `needs_signature` (another step), `done` (final result in `step.result`), or `failed` (details in `step.error`).

### Step 7 — Track orders and positions

```http
GET https://execution.kairos.trade/v3/wallets/0xYourWalletAddress/orders
GET https://execution.kairos.trade/v3/wallets/0xYourWalletAddress/positions
```

Both require wallet authentication (`Authorization: SIWE <token>` from a `login` action, or EIP-712 Partner Delegation headers).

### Step 8 — Cancel an order

```http
POST https://execution.kairos.trade/v3/actions
X-Kairos-Partner-Id: <your-partner-id>
Content-Type: application/json

{
  "wallet": "0xYourWalletAddress",
  "action": {
    "type": "cancel",
    "orderIds": ["<order_id>"]
  }
}
```

You can also cancel all open orders for the wallet with `{ "type": "cancel", "all": true }`.

---

## Using the TypeScript SDK (`@kairos.trade/sdk`)

`WalletClient` drives the entire step loop automatically with any EIP-1193 provider:

```ts
import { createKairos } from "@kairos.trade/sdk";

const kairos = createKairos({
  wallet: {
    baseUrl: "https://execution.kairos.trade",
    partnerId: process.env.KAIROS_PARTNER_ID!,
    provider: window.ethereum, // any EIP-1193 provider
  },
});

const status = await kairos.wallet!.status(walletAddress);
if (!status.venues?.polymarket?.ready) {
  await kairos.wallet!.setup(walletAddress, { venues: ["polymarket"] });
}

const placed = await kairos.wallet!.order(walletAddress, {
  market: "polymarket:<market_id>",
  outcome: "Yes",
  side: "buy",
  price: "0.01",
  size: "5",
  timeInForce: "GTC",
});

await kairos.wallet!.cancel(walletAddress, [placed.orderId]);
```

---

## Advanced `/v3` capabilities

Trade plans, on-chain intents and partner fees are live in production. `@kairos.trade/sdk@0.5.0` exposes them through `kairos.wallet.tradePlans`, `kairos.wallet.onchain` and `kairos.wallet.fees`.

- **Trade Plans (`/v3/trade-plans`)** — multi-step funded trade execution (bridge/funding + order + reporting) with `POST /v3/trade-plans`, `POST /v3/trade-plans/routed`, `POST /v3/trade-plans/{id}/answers`, and `POST /v3/trade-plans/{id}/execute`.
- **On-chain Intents (`/v3/onchain-intents`)** — CTF split, merge, and redeem operations (`POST /v3/onchain-intents`, `POST /v3/onchain-intents/{id}/execute`).
- **Partner Fees (`/v3/fees`)** — inspect accrued partner fees (`GET /v3/fees`) and settle (`POST /v3/fees/settlements`).
- **Order lookup by client ID (`GET /v3/wallets/{address}/orders/by-client`)**: staging only for now. It reaches production with the next release.

See the runnable examples: [`examples/python/v3_wallet_order.py`](../examples/python/v3_wallet_order.py) and [`examples/typescript/v3-wallet-order.ts`](../examples/typescript/v3-wallet-order.ts).
