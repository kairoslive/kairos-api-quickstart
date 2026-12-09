#!/usr/bin/env python3
"""Verify every API endpoint and schema claim in this repo against the live Kairos OpenAPI specs.

Checks:
  1. https://app.kairos.trade/openapi/kairos.json (Execution /orders, Market Data /v1, Data API)
  2. https://docs.kairos.trade/openapi/wallet-api.json (v3 Partner Wallet API /v3)

Exit 0 when all claims match; exit 1 with a concise list of mismatches otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

KAIROS_SPEC_URL = "https://app.kairos.trade/openapi/kairos.json"
WALLET_SPEC_URL = "https://docs.kairos.trade/openapi/wallet-api.json"
USER_AGENT = "kairos-api-quickstart-verifier/1.0"

# Endpoints referenced in docs/ and examples/ against kairos.json
KAIROS_ENDPOINTS: list[tuple[str, str]] = [
    # Execution Trading API (/orders)
    ("POST", "/orders"),
    ("GET", "/orders"),
    ("GET", "/orders/{order_id}"),
    ("POST", "/orders/{order_id}/cancel"),
    ("POST", "/orders/cancel-batch"),
    ("POST", "/orders/cancel-all"),
    ("POST", "/orders/{order_id}/amend"),
    ("GET", "/exchanges"),
    ("GET", "/exchanges/{exchange_id}/capabilities"),
    ("POST", "/exchanges/polymarket/enable-trading"),
    ("POST", "/exchanges/kalshi/enable-trading"),
    ("POST", "/exchanges/predictfun/enable-trading"),
    # Market Data API (/v1)
    ("GET", "/v1/markets"),
    ("GET", "/v1/markets/{provider}/{market_id}"),
    ("POST", "/v1/markets/batch"),
    ("GET", "/v1/markets/{provider}/{market_id}/orderbook"),
    ("GET", "/v1/markets/tick-size"),
    ("POST", "/v1/markets/tick-size/batch"),
    ("GET", "/v1/candles"),
    ("POST", "/v1/candles/batch"),
    ("GET", "/v1/trades"),
    ("GET", "/v1/trades/tape"),
    ("GET", "/v1/trades/metrics"),
    ("GET", "/v1/marks"),
    ("GET", "/v1/resolutions"),
    ("GET", "/v1/events"),
    ("GET", "/v1/events/{event_id}"),
    ("GET", "/v1/matched-markets"),
    ("GET", "/v1/matched-markets/{market_id}"),
    ("POST", "/v1/market-identifiers/resolve"),
    # Data API
    ("GET", "/api/markets/discover/v2"),
    ("GET", "/search/markets-and-events"),
    ("GET", "/trader-stats/summary/{wallet_address}"),
    ("GET", "/trader-stats/positions/{wallet_address}"),
    ("GET", "/trader-stats/pnl-history/{wallet_address}"),
    ("GET", "/trader-stats/trades/{wallet_address}"),
    ("GET", "/top-holders"),
]

# Endpoints referenced in docs/ and examples/ against wallet-api.json (/v3)
WALLET_V3_ENDPOINTS: list[tuple[str, str]] = [
    ("GET", "/v3/wallets/{address}"),
    ("GET", "/v3/wallets/{address}/orders"),
    ("GET", "/v3/wallets/{address}/positions"),
    ("POST", "/v3/wallets/{address}/route-quote"),
    ("POST", "/v3/actions"),
    ("GET", "/v3/actions/{id}"),
    ("POST", "/v3/actions/{id}"),
    ("POST", "/v3/trade-plans"),
    ("POST", "/v3/trade-plans/routed"),
    ("GET", "/v3/trade-plans/{id}"),
    ("POST", "/v3/trade-plans/{id}/answers"),
    ("POST", "/v3/trade-plans/{id}/execute"),
    ("POST", "/v3/onchain-intents"),
    ("GET", "/v3/onchain-intents/{id}"),
    ("POST", "/v3/onchain-intents/{id}/execute"),
    ("GET", "/v3/fees"),
    ("POST", "/v3/fees/settlements"),
]


def load_spec(source: str) -> dict:
    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(source, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    return json.loads(Path(source).read_text(encoding="utf-8"))


def check_endpoints(spec: dict, expected: list[tuple[str, str]], label: str) -> list[str]:
    paths = spec.get("paths") or {}
    errors: list[str] = []
    for method, path in expected:
        entry = paths.get(path)
        if not isinstance(entry, dict):
            errors.append(f"[{label}] missing path: {method} {path}")
            continue
        if method.lower() not in entry:
            have = ", ".join(k.upper() for k in entry if k in ("get", "post", "put", "delete", "patch"))
            errors.append(f"[{label}] missing method {method} on {path} (have: {have})")
    return errors


def check_schemas(kairos_spec: dict, wallet_spec: dict) -> list[str]:
    errors: list[str] = []
    # Check OrderSubmitRequest required fields in kairos.json
    schemas = (kairos_spec.get("components") or {}).get("schemas") or {}
    order_req = schemas.get("OrderSubmitRequest")
    if isinstance(order_req, dict):
        required = set(order_req.get("required") or [])
        for field in ("exchange_id", "market_id", "side", "kind", "quantity"):
            if field not in required:
                errors.append(f"[kairos.json] OrderSubmitRequest.required missing '{field}'")

    # Check WalletActionRequest & WalletActionStep in wallet-api.json
    w_schemas = (wallet_spec.get("components") or {}).get("schemas") or {}
    for name in ("WalletActionRequest", "WalletActionAnswer", "WalletActionStep"):
        if name not in w_schemas:
            errors.append(f"[wallet-api.json] missing schema '{name}'")

    return errors


def unwrap_kairos_bundle(spec: dict) -> dict:
    """Merge paths and component schemas from kairos.json's `services[].spec` bundle."""
    if "paths" in spec:
        return spec
    merged_paths: dict = {}
    merged_schemas: dict = {}
    for svc in spec.get("services") or []:
        inner = svc.get("spec") or {}
        for path, ops in (inner.get("paths") or {}).items():
            merged_paths.setdefault(path, {}).update(ops)
        for name, schema in ((inner.get("components") or {}).get("schemas") or {}).items():
            merged_schemas.setdefault(name, schema)
    return {"paths": merged_paths, "components": {"schemas": merged_schemas}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", default=KAIROS_SPEC_URL, help="Path or URL to kairos.json")
    parser.add_argument("--wallet-spec", default=WALLET_SPEC_URL, help="Path or URL to wallet-api.json")
    args = parser.parse_args()

    kairos_spec = unwrap_kairos_bundle(load_spec(args.spec))
    wallet_spec = load_spec(args.wallet_spec)

    errors: list[str] = []
    errors.extend(check_endpoints(kairos_spec, KAIROS_ENDPOINTS, "kairos.json"))
    errors.extend(check_endpoints(wallet_spec, WALLET_V3_ENDPOINTS, "wallet-api.json"))
    errors.extend(check_schemas(kairos_spec, wallet_spec))

    if errors:
        print("Contract verification FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    total = len(KAIROS_ENDPOINTS) + len(WALLET_V3_ENDPOINTS)
    print(f"Contract verification PASSED ({total} endpoints + schemas verified).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
