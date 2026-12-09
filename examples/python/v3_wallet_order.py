#!/usr/bin/env python3
"""Kairos v3 Partner Wallet Execution quickstart.

Flow:
  1. Find an active market on md.kairos.trade
  2. Check wallet readiness & balances: GET /v3/wallets/{address}
  3. Start an order action:             POST /v3/actions
  4. Sign EIP-1193 prompts locally:     POST /v3/actions/{id}
  5. Poll until done:                   GET /v3/actions/{id}
  6. Cancel the resting order:          POST /v3/actions (type: "cancel")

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

EXECUTION_URL = os.environ.get("KAIROS_EXECUTION_URL", "https://execution.kairos.trade").rstrip("/")
MARKET_DATA_URL = os.environ.get("KAIROS_MARKET_DATA_URL", "https://md.kairos.trade").rstrip("/")
USER_AGENT = "kairos-api-quickstart/1.0"

DEFAULT_PRICE = "0.01"
DEFAULT_SIZE = "600"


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
    def __init__(self, partner_id: str) -> None:
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-Kairos-Partner-Id": partner_id,
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            }
        )

    def _check(self, resp: requests.Response) -> dict:
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status_code} {resp.url}: {resp.text[:400]}")
        return resp.json()

    def wallet_status(self, address: str) -> dict:
        return self._check(self._session.get(f"{EXECUTION_URL}/v3/wallets/{address}", timeout=20))

    def start_action(self, wallet: str, action: dict) -> dict:
        return self._check(
            self._session.post(f"{EXECUTION_URL}/v3/actions", json={"wallet": wallet, "action": action}, timeout=30)
        )

    def answer_action(self, action_id: str, answer: dict) -> dict:
        return self._check(
            self._session.post(f"{EXECUTION_URL}/v3/actions/{action_id}", json=answer, timeout=30)
        )

    def get_action(self, action_id: str) -> dict:
        return self._check(self._session.get(f"{EXECUTION_URL}/v3/actions/{action_id}", timeout=20))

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


def pick_market(provider: str, outcome_label: str) -> tuple[str, str, str]:
    resp = requests.get(
        f"{MARKET_DATA_URL}/v1/markets",
        params={"provider": provider, "limit": 20},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    resp.raise_for_status()
    wanted = outcome_label.strip().lower()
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", default="polymarket", help="polymarket | predictfun | hyperliquid")
    parser.add_argument("--outcome", default="yes", help="outcome label (default: yes)")
    parser.add_argument("--market", help="explicit market ref '<venue>:<market_id>'")
    parser.add_argument("--price", default=DEFAULT_PRICE, help="limit price on 0-1 scale")
    parser.add_argument("--size", default=DEFAULT_SIZE, help="shares")
    parser.add_argument("--dry-run", action="store_true", help="read-only: find market and check wallet status")
    args = parser.parse_args()

    partner_id = os.environ.get("KAIROS_PARTNER_ID", "").strip()
    private_key = os.environ.get("KAIROS_WALLET_PRIVATE_KEY", "").strip()
    wallet_address = os.environ.get("KAIROS_WALLET_ADDRESS", "").strip()

    if args.market:
        market_ref, outcome_name, title = args.market, args.outcome.title(), args.market
    else:
        print(f"1. Finding an active {args.provider} market ...")
        market_ref, outcome_name, title = pick_market(args.provider, args.outcome)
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
            print(f"\n3. Checking wallet status for {wallet_address} ...")
            status = V3PartnerClient(partner_id).wallet_status(wallet_address)
            print(f"   venues={list((status.get('venues') or {}).keys())}")
        else:
            print("\n--dry-run: set KAIROS_PARTNER_ID and KAIROS_WALLET_ADDRESS to also check /v3/wallets/{address}.")
        return 0

    if not partner_id or not private_key:
        sys.exit("Missing KAIROS_PARTNER_ID or KAIROS_WALLET_PRIVATE_KEY in environment/.env.")

    key_hex = private_key if private_key.startswith("0x") else "0x" + private_key
    account = Account.from_key(key_hex)
    client = V3PartnerClient(partner_id)

    print("\n3. Checking wallet readiness ...")
    status = client.wallet_status(account.address)
    print(f"   venues={list((status.get('venues') or {}).keys())}")

    print("\n4. Submitting /v3 order action ...")
    placed = client.run_action(account, order_action)
    result = placed.get("result") or {}
    order_id = result.get("orderId") or result.get("order_id")
    print(f"   placed order_id={order_id}")

    if order_id:
        print("\n5. Cancelling resting order ...")
        client.run_action(account, {"type": "cancel", "orderIds": [order_id]})
        print("   cancelled.")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(f"error: {exc}")
