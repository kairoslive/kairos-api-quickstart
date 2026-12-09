#!/usr/bin/env python3
"""Kairos v3 Partner Wallet Execution quickstart.

Flow:
  1. Find an active market on md.kairos.trade (or staging-md.kairos.trade with KAIROS_ENV=staging)
  2. Check wallet readiness & balances: GET /v3/wallets/{address}
  3. Run venue setup if needed:         POST /v3/actions (type: "setup")
  4. Sign in with SIWE:                 POST /v3/actions (type: "login")
  5. Preview route quote:               POST /v3/wallets/{address}/route-quote
  6. Submit resting limit order:        POST /v3/actions (type: "order")
     -> sign EIP-1193/EIP-712 prompts -> POST /v3/actions/{id} -> poll GET /v3/actions/{id}
  7. Read order back:                   GET /v3/wallets/{address}/orders
  8. Cancel resting order & confirm:    POST /v3/actions (type: "cancel") -> GET /v3/wallets/{address}/orders

Run with --dry-run first to inspect market selection and wallet status without placing an order.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import requests
from eth_account import Account
from eth_account.messages import encode_defunct, encode_typed_data

USER_AGENT = "kairos-api-quickstart/1.0"

# 5 shares at $0.01 = $0.05 notional: meets Polymarket's 5-share minimum while staying unmarketable.
DEFAULT_PRICE = "0.01"
DEFAULT_SIZE = "5"


def load_dotenv() -> None:
    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))
        return


def resolve_urls() -> tuple[str, str]:
    staging = os.environ.get("KAIROS_ENV", "").strip().lower() == "staging"
    execution_url = os.environ.get(
        "KAIROS_EXECUTION_URL",
        "https://staging-execution.kairos.trade" if staging else "https://execution.kairos.trade",
    ).rstrip("/")
    market_data_url = os.environ.get(
        "KAIROS_MARKET_DATA_URL",
        "https://staging-md.kairos.trade" if staging else "https://md.kairos.trade",
    ).rstrip("/")
    return execution_url, market_data_url


def sign_eip1193(account: Account, req: dict) -> str:
    """Sign an EIP-1193 request returned by /v3/actions using a local eth_account."""
    method = req.get("method")
    params = req.get("params") or []
    if method == "eth_signTypedData_v4":
        payload = json.loads(params[1]) if isinstance(params[1], str) else params[1]
        signed = account.sign_message(encode_typed_data(full_message=payload))
        sig = signed.signature.hex()
        return sig if sig.startswith("0x") else "0x" + sig
    if method == "personal_sign":
        msg = params[0]
        if isinstance(msg, str) and msg.startswith("0x"):
            signed = account.sign_message(encode_defunct(hexstr=msg))
        else:
            signed = account.sign_message(encode_defunct(text=str(msg)))
        sig = signed.signature.hex()
        return sig if sig.startswith("0x") else "0x" + sig
    raise RuntimeError(f"Unsupported EIP-1193 signing method in local example: {method}")


class V3PartnerClient:
    def __init__(self, execution_url: str, partner_id: str) -> None:
        self._execution_url = execution_url
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-Kairos-Partner-Id": partner_id,
                "X-Kairos-Wallet-Api": "2",
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            }
        )

    def set_siwe_token(self, token: str) -> None:
        self._session.headers["Authorization"] = f"SIWE {token}"

    def _check(self, resp: requests.Response) -> dict:
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status_code} {resp.url}: {resp.text[:400]}")
        return resp.json()

    def wallet_status(self, address: str) -> dict:
        return self._check(self._session.get(f"{self._execution_url}/v3/wallets/{address}", timeout=20))

    def list_orders(self, address: str, *, open_only: bool = False, limit: int = 20) -> dict:
        params = {"open": "true" if open_only else "false", "limit": str(limit)}
        return self._check(
            self._session.get(f"{self._execution_url}/v3/wallets/{address}/orders", params=params, timeout=20)
        )

    def route_quote(self, address: str, body: dict) -> requests.Response:
        return self._session.post(
            f"{self._execution_url}/v3/wallets/{address}/route-quote", json=body, timeout=20
        )

    def start_action(self, wallet: str, action: dict) -> dict:
        return self._check(
            self._session.post(
                f"{self._execution_url}/v3/actions", json={"wallet": wallet, "action": action}, timeout=30
            )
        )

    def answer_action(self, action_id: str, answer: dict) -> dict:
        return self._check(
            self._session.post(f"{self._execution_url}/v3/actions/{action_id}", json=answer, timeout=30)
        )

    def get_action(self, action_id: str) -> dict:
        return self._check(self._session.get(f"{self._execution_url}/v3/actions/{action_id}", timeout=20))

    def run_action(self, account: Account, action: dict, timeout_s: float = 45.0) -> dict:
        step = self.start_action(account.address, action)
        action_id = step["id"]
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            status = step.get("status")
            print(f"   action={action_id} status={status} desc={step.get('description')}")
            if status == "done":
                return step
            if status == "failed":
                raise RuntimeError(f"Action failed: {step.get('error')}")
            if status == "needs_signature":
                answer: dict = {"signature": sign_eip1193(account, step["request"])}
                if step.get("orderRequest"):
                    answer["orderSignature"] = sign_eip1193(account, step["orderRequest"])
                step = self.answer_action(action_id, answer)
            else:
                time.sleep(1.0)
                step = self.get_action(action_id)
        raise TimeoutError(f"Action {action_id} did not settle within {timeout_s}s")


def pick_market(market_data_url: str, provider: str, outcome_label: str) -> tuple[str, str, str]:
    wanted = outcome_label.strip().lower()
    # Prefer live cross-venue events so both /route-quote and direct /v3 orders work.
    ev_resp = requests.get(
        f"{market_data_url}/v1/events",
        params={"limit": 10},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    if ev_resp.ok:
        for ev in ev_resp.json().get("events", []):
            for market in ev.get("markets") or []:
                outcomes = market.get("outcomes") or {}
                outcome_name = outcomes.get(wanted) or outcomes.get("yes")
                if not outcome_name:
                    continue
                for venue in market.get("venues") or []:
                    if venue.get("exchange_id") == provider and venue.get("market_id"):
                        return (
                            f"{provider}:{venue['market_id']}",
                            outcome_name,
                            market.get("title") or ev.get("title") or venue["market_id"],
                        )

    resp = requests.get(
        f"{market_data_url}/v1/markets",
        params={"provider": provider, "limit": 20},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    resp.raise_for_status()
    for market in resp.json().get("markets", []):
        for outcome in market.get("outcomes") or []:
            norm = (outcome.get("normalized_outcome") or outcome.get("outcome") or "").lower()
            if norm == wanted:
                # Polymarket /v3 market refs use condition_id (0x...) when present.
                ref_id = market.get("condition_id") or market["market_id"]
                return f"{provider}:{ref_id}", outcome["outcome"], market.get("title") or market["market_id"]
    raise RuntimeError(f"No {provider} market found with outcome '{outcome_label}'")


def main() -> int:
    load_dotenv()
    execution_url, market_data_url = resolve_urls()

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", default="polymarket", help="polymarket | predictfun | hyperliquid")
    parser.add_argument("--outcome", default="yes", help="outcome label (default: yes)")
    parser.add_argument("--market", help="explicit market ref '<venue>:<market_id>'")
    parser.add_argument("--price", default=DEFAULT_PRICE, help="limit price on 0-1 scale")
    parser.add_argument("--size", default=DEFAULT_SIZE, help="shares (default: 5)")
    parser.add_argument("--dry-run", action="store_true", help="read-only: find market and check wallet status")
    args = parser.parse_args()

    partner_id = os.environ.get("KAIROS_PARTNER_ID", "").strip()
    private_key = os.environ.get("KAIROS_WALLET_PRIVATE_KEY", "").strip()
    wallet_address = os.environ.get("KAIROS_WALLET_ADDRESS", "").strip()

    if args.market:
        market_ref, outcome_name, title = args.market, args.outcome, args.market
    else:
        print(f"1. Finding an active {args.provider} market ({market_data_url}) ...")
        market_ref, outcome_name, title = pick_market(market_data_url, args.provider, args.outcome)
    print(f"   {title}")
    print(f"   market={market_ref} outcome={outcome_name}")

    order_action = {
        "type": "order",
        "market": market_ref,
        "outcome": outcome_name,
        "side": "buy",
        "price": str(args.price),
        "size": str(args.size),
        "timeInForce": "GTC",
        "clientOrderId": str(uuid.uuid4()),
    }
    print(f"\n2. Planned /v3 order action:\n   {json.dumps(order_action)}")

    if args.dry_run:
        if partner_id and wallet_address:
            print(f"\n3. Checking wallet status ({execution_url}) ...")
            status = V3PartnerClient(execution_url, partner_id).wallet_status(wallet_address)
            print(f"   venues={list((status.get('venues') or {}).keys())}")
        else:
            print("\n--dry-run: set KAIROS_PARTNER_ID and KAIROS_WALLET_ADDRESS to also check /v3/wallets/{address}.")
        return 0

    if not partner_id or not private_key:
        sys.exit("Missing KAIROS_PARTNER_ID or KAIROS_WALLET_PRIVATE_KEY in environment/.env.")

    key_hex = private_key if private_key.startswith("0x") else "0x" + private_key
    account = Account.from_key(key_hex)
    client = V3PartnerClient(execution_url, partner_id)

    print(f"\n3. Checking wallet readiness ({execution_url}) ...")
    status = client.wallet_status(account.address)
    venues = status.get("venues") or {}
    venue_info = venues.get(args.provider) or {}
    print(f"   venues={list(venues.keys())} {args.provider}_ready={venue_info.get('ready')}")

    if not venue_info.get("ready"):
        print(f"\n3b. Running /v3 setup for {args.provider} ...")
        client.run_action(account, {"type": "setup", "venue": args.provider})

    print("\n4. Signing in with SIWE (for /route-quote and /orders reads) ...")
    login_step = client.run_action(account, {"type": "login"})
    siwe_token = (login_step.get("result") or {}).get("token")
    if siwe_token:
        client.set_siwe_token(siwe_token)
        print("   SIWE session established.")

    print("\n5. Previewing /v3 route-quote (read-only) ...")
    quote_resp = client.route_quote(
        account.address,
        {"market": market_ref, "outcome": outcome_name, "size": str(args.size), "maxPrice": "0.99"},
    )
    if quote_resp.ok:
        q = quote_resp.json()
        print(f"   planned={q.get('planned')} unfilled={q.get('unfilled')} legs={len(q.get('legs') or [])}")
    else:
        # Unlinked single-venue markets return 404/400 on route-quote; direct /v3 order still works.
        print(f"   route-quote HTTP {quote_resp.status_code}: {quote_resp.text[:160]}")

    order_id: str | None = None
    try:
        print("\n6. Submitting /v3 order action ...")
        placed = client.run_action(account, order_action)
        result = placed.get("result") or {}
        order_id = result.get("orderId") or result.get("order_id")
        print(f"   placed order_id={order_id}")

        if siwe_token and order_id:
            print("\n7. Reading order back from GET /v3/wallets/{address}/orders ...")
            orders_page = client.list_orders(account.address, open_only=True, limit=20)
            orders = orders_page.get("orders") or []
            found = next((o for o in orders if o.get("orderId") == order_id or o.get("id") == order_id), None)
            print(f"   open_orders={len(orders)} matched={'yes' if found else 'no'}")
    finally:
        if order_id:
            print("\n8. Cancelling resting order ...")
            client.run_action(account, {"type": "cancel", "orderIds": [order_id]})
            if siwe_token:
                still_open = True
                for _ in range(10):
                    after = client.list_orders(account.address, open_only=True, limit=20)
                    still_open = any(
                        o.get("orderId") == order_id or o.get("id") == order_id for o in (after.get("orders") or [])
                    )
                    if not still_open:
                        break
                    time.sleep(1.5)
                print(f"   cancelled confirmed (still_open={still_open}).")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(f"error: {exc}")
