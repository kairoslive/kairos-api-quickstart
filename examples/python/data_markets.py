#!/usr/bin/env python3
"""Kairos Data APIs quickstart (read-only, no credentials required).

Demonstrates:
  1. Market Data API (md.kairos.trade): active markets, matched events, orderbook
  2. Data API (data.kairos.trade): Discover v2 feed
"""

from __future__ import annotations

import argparse
import os
import sys

import requests

_STAGING = os.environ.get("KAIROS_ENV", "").strip().lower() == "staging"
MARKET_DATA_URL = os.environ.get(
    "KAIROS_MARKET_DATA_URL",
    "https://staging-md.kairos.trade" if _STAGING else "https://md.kairos.trade",
).rstrip("/")
DATA_URL = os.environ.get(
    "KAIROS_DATA_URL",
    "https://staging-data.kairos.trade" if _STAGING else "https://data.kairos.trade",
).rstrip("/")
HEADERS = {"User-Agent": "kairos-api-quickstart/1.0"}


def get_json(url: str, params: dict | None = None) -> dict | list:
    resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", default="polymarket", help="polymarket | kalshi | predictfun | hyperliquid")
    parser.add_argument("--limit", type=int, default=3, help="items per endpoint")
    args = parser.parse_args()

    print(f"1. Active {args.provider} markets ({MARKET_DATA_URL}/v1/markets)")
    markets_resp = get_json(f"{MARKET_DATA_URL}/v1/markets", {"provider": args.provider, "limit": args.limit})
    markets = markets_resp.get("markets", []) if isinstance(markets_resp, dict) else []
    for m in markets[: args.limit]:
        outcomes = ", ".join(o.get("outcome", "?") for o in (m.get("outcomes") or []))
        print(f"   - {m.get('market_id')}: {m.get('title')} [{outcomes}]")

    print(f"\n2. Cross-venue matched events ({MARKET_DATA_URL}/v1/events)")
    events_resp = get_json(f"{MARKET_DATA_URL}/v1/events", {"limit": args.limit})
    events = events_resp.get("events", []) if isinstance(events_resp, dict) else []
    for ev in events[: args.limit]:
        print(f"   - {ev.get('event_id') or ev.get('id')}: {ev.get('title')}")

    print(f"\n3. Discover v2 ({DATA_URL}/api/markets/discover/v2)")
    discover_resp = get_json(f"{DATA_URL}/api/markets/discover/v2", {"limit": args.limit})
    items = discover_resp.get("markets") or discover_resp.get("items") or discover_resp.get("events") or []
    print(f"   returned {len(items)} items")

    print("\nDone.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.HTTPError as exc:
        sys.exit(f"HTTP error: {exc}")
