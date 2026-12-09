# Authentication

Kairos supports three authentication mechanisms depending on which API surface you integrate:

| Surface | Mechanism | Headers |
|---|---|---|
| **Data APIs** (`md.kairos.trade`, `data.kairos.trade`) | Public anonymous tier (optional API key for higher limits) | None required |
| **v3 Partner Wallet API** (`/v3/*`) | Partner ID + wallet signature (SIWE `login` or EIP-712 Partner Delegation) | `X-Kairos-Partner-Id` + `Authorization: Bearer ...` or `X-Kairos-Delegation` + `X-Kairos-Delegation-Signature` |
| **Trading API** (`/orders/*`) | API Key triple | `X-Client-Id`, `X-Api-Key`, `X-Api-Secret` |

Always send an explicit `User-Agent` header on every request.

---

## 1. Partner ID & v3 Wallet Auth (`/v3`)

### Partner ID (`X-Kairos-Partner-Id`)
Partner applications receive a `partnerId` from Kairos and send it on every `/v3` request:

```http
X-Kairos-Partner-Id: <your-partner-id>
```

### SIWE Wallet Session (`login` action)
Reading private wallet state (`GET /v3/wallets/{address}/orders`, `GET /v3/wallets/{address}/positions`) requires proving wallet ownership. Start a `login` action:

```http
POST https://execution.kairos.trade/v3/actions
X-Kairos-Partner-Id: <your-partner-id>
Content-Type: application/json

{ "wallet": "0xYourWalletAddress", "action": { "type": "login" } }
```

Sign the returned `personal_sign` (SIWE) challenge and POST `{ "signature": "0x..." }` to `/v3/actions/{id}`. The completed step returns a bearer token to send as:

```http
Authorization: Bearer <token>
```

### EIP-712 Partner Delegations
For server-side partner backends that need scoped access to a user's `/v3` reads or writes without prompting on every request, the user signs an EIP-712 `Delegation` message once:

- **Domain**: `{ "name": "Kairos Partner Delegation", "version": "1", "chainId": 137 }`
- **PrimaryType**: `Delegation`
- **Fields**: `user` (`address`), `delegate` (`address`), `scopes` (`string`, comma-separated e.g. `"trade:read,position:read"`), `issuedAt` (`uint256`), `expiresAt` (`uint256`), `nonce` (`bytes32`).

Send the JSON-encoded grant (snake_case timestamps `issued_at` / `expires_at`) and its 65-byte hex signature on each request:

```http
X-Kairos-Delegation: {"user":"0x...","delegate":"0x...","scopes":"trade:read,position:read","issued_at":1700000000,"expires_at":1700001800,"nonce":"0x..."}
X-Kairos-Delegation-Signature: 0x...
```

---

## 2. API Keys (Trading API `/orders`)

Create an API token at **kairos.trade → Profile → Settings → API Tokens → Create API token**.

You receive three values (shown once):

| UI label | Header | Env var (`.env.example`) |
|---|---|---|
| Client ID | `X-Client-Id` | `KAIROS_CLIENT_ID` |
| API key | `X-Api-Key` | `KAIROS_API_KEY` |
| Client secret | `X-Api-Secret` | `KAIROS_CLIENT_SECRET` (or `KAIROS_API_SECRET`) |

**All three headers are required on every authenticated request.** A partial set is rejected with `401` — it does not fall back to the anonymous tier.

### Scopes
- `trade:execute` — `POST /orders`, `POST /orders/{order_id}/cancel`, `POST /orders/cancel-batch`, `POST /orders/cancel-all`, `POST /orders/{order_id}/amend`.
- `trade:read` — `GET /orders`, `GET /orders/{order_id}`.
- `position:read` — reading positions and balances.

Use a **Read-only** token for monitoring/analytics and a **Trading** token (ideally with an **IP allowlist**) only for services that place orders.

---

## Key Hygiene

- Store credentials in `.env` (gitignored) or a secrets manager — never commit them or paste them into prompts/logs.
- Rotate any key or private key immediately if exposed.
- Keep `KAIROS_API_SECRET` and `KAIROS_WALLET_PRIVATE_KEY` server-side only; never ship API secrets to browsers.
