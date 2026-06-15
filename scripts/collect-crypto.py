#!/usr/bin/env python3
"""Collect crypto market flow from Upbit and Binance and emit a crypto snapshot.

The crypto sector does not attempt investor-type segmentation. It uses real market
volume and momentum from KRW and global USDT markets, then maps them into the shared
Capital Flow snapshot schema.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RAW = ROOT / "data" / "raw" / "crypto.json"
DEFAULT_OUTPUT = ROOT / "public" / "data" / "crypto-snapshot.json"

CRYPTO_ASSETS = [
    {"id": "crypto.btc", "symbol": "BTC", "label": "비트코인", "upbit": "KRW-BTC", "binance": "BTCUSDT"},
    {"id": "crypto.eth", "symbol": "ETH", "label": "이더리움", "upbit": "KRW-ETH", "binance": "ETHUSDT"},
    {"id": "crypto.sol", "symbol": "SOL", "label": "솔라나", "upbit": "KRW-SOL", "binance": "SOLUSDT"},
    {"id": "crypto.xrp", "symbol": "XRP", "label": "XRP", "upbit": "KRW-XRP", "binance": "XRPUSDT"},
    {"id": "crypto.doge", "symbol": "DOGE", "label": "도지코인", "upbit": "KRW-DOGE", "binance": "DOGEUSDT"},
]
UPBIT_MARKETS = [asset["upbit"] for asset in CRYPTO_ASSETS]
BINANCE_SYMBOLS = [asset["binance"] for asset in CRYPTO_ASSETS]


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    if math.isnan(value) or math.isinf(value):
        return low
    return max(low, min(high, value))


def request_json(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "capital-flow-map/0.1"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def weighted_average(items: list[tuple[float, float]]) -> float:
    total = sum(max(0.0, weight) for _, weight in items)
    if total <= 0:
        return 0.0
    return sum(value * max(0.0, weight) for value, weight in items) / total


def momentum_score(percent: float) -> float:
    # -10% ~= 0, 0% ~= 50, +10% ~= 100
    return clamp(50 + percent * 5)


def volume_score_krw(total_krw_volume: float) -> float:
    # Log-scale because crypto volume is heavy-tailed. 1e11 KRW ~= 20, 1e13 KRW ~= 100.
    if total_krw_volume <= 0:
        return 0
    return clamp((math.log10(total_krw_volume) - 11) / 2 * 80 + 20)


def minmax_score(value: float, values: list[float], *, neutral: float = 50.0) -> float:
    clean = [item for item in values if not math.isnan(item) and not math.isinf(item)]
    if not clean:
        return neutral
    lo, hi = min(clean), max(clean)
    if abs(hi - lo) < 1e-9:
        return neutral
    return clamp((value - lo) / (hi - lo) * 100)


def volatility_heat(changes: list[float]) -> float:
    if len(changes) < 2:
        return clamp(abs(changes[0]) * 8 if changes else 0)
    return clamp(statistics.pstdev(changes) * 12 + max(abs(v) for v in changes) * 2.2)


def market_pressure(price_momentum: float, traded_value: float, volatility: float) -> int:
    pressure = traded_value * 0.42 + price_momentum * 0.46 - max(0.0, volatility - 70) * 0.12 + 6
    return round(clamp(pressure))


def build_snapshot(sector_id: str, traded_value_score: float, price_momentum_score: float, heat: float, liquidity_trend: float, label: str, narrative: str) -> dict[str, Any]:
    pressure = market_pressure(price_momentum_score, traded_value_score, heat)
    return {
        "sectorId": sector_id,
        "tradedValueScore": round(traded_value_score),
        "priceMomentumScore": round(price_momentum_score),
        "netBuyScore": {"retail": pressure, "institution": pressure, "foreign": pressure},
        "volatilityHeat": round(heat),
        "liquidityTrend": round(liquidity_trend),
        "narrative": narrative,
        "sourceQuality": {"marketPressure": "upbit_binance_24h", "label": label},
    }


def collect() -> dict[str, Any]:
    upbit_query = urllib.parse.urlencode({"markets": ",".join(UPBIT_MARKETS)})
    upbit_rows = request_json(f"https://api.upbit.com/v1/ticker?{upbit_query}")
    binance_rows = [request_json(f"https://api.binance.com/api/v3/ticker/24hr?symbol={symbol}") for symbol in BINANCE_SYMBOLS]

    upbit_by_market: dict[str, dict[str, Any]] = {}
    upbit_metrics = []
    for row in upbit_rows:
        krw_volume = float(row.get("acc_trade_price_24h") or 0)
        change_percent = float(row.get("signed_change_rate") or 0) * 100
        item = {
            "market": row.get("market"),
            "tradePrice": float(row.get("trade_price") or 0),
            "krwVolume24h": krw_volume,
            "changePercent24h": change_percent,
        }
        upbit_metrics.append(item)
        upbit_by_market[str(item["market"])] = item

    binance_by_symbol: dict[str, dict[str, Any]] = {}
    binance_metrics = []
    for row in binance_rows:
        quote_volume = float(row.get("quoteVolume") or 0)
        change_percent = float(row.get("priceChangePercent") or 0)
        item = {
            "symbol": row.get("symbol"),
            "lastPrice": float(row.get("lastPrice") or 0),
            "usdtVolume24h": quote_volume,
            "changePercent24h": change_percent,
        }
        binance_metrics.append(item)
        binance_by_symbol[str(item["symbol"])] = item

    asset_metrics: list[dict[str, Any]] = []
    for asset in CRYPTO_ASSETS:
        upbit = upbit_by_market.get(asset["upbit"], {})
        binance = binance_by_symbol.get(asset["binance"], {})
        upbit_volume = float(upbit.get("krwVolume24h") or 0)
        binance_volume = float(binance.get("usdtVolume24h") or 0)
        upbit_change = float(upbit.get("changePercent24h") or 0)
        binance_change = float(binance.get("changePercent24h") or 0)
        combined_momentum = upbit_change * 0.55 + binance_change * 0.45
        # This is a scoring proxy, not a currency conversion: KRW local interest plus global USDT liquidity.
        combined_volume_proxy = upbit_volume + binance_volume * 1300
        asset_metrics.append({
            **asset,
            "upbitKrwVolume24h": upbit_volume,
            "binanceUsdtVolume24h": binance_volume,
            "combinedVolumeProxy": combined_volume_proxy,
            "upbitMomentum24h": upbit_change,
            "binanceMomentum24h": binance_change,
            "combinedMomentum24h": combined_momentum,
            "heat": volatility_heat([upbit_change, binance_change]),
        })

    volume_values = [item["combinedVolumeProxy"] for item in asset_metrics]
    individual_snapshots = []
    for item in asset_metrics:
        traded_value_score = minmax_score(item["combinedVolumeProxy"], volume_values, neutral=50.0)
        price_momentum_score = momentum_score(item["combinedMomentum24h"])
        liquidity_trend = clamp(traded_value_score * 0.68 + price_momentum_score * 0.32)
        individual_snapshots.append(build_snapshot(
            item["id"],
            traded_value_score,
            price_momentum_score,
            item["heat"],
            liquidity_trend,
            item["label"],
            f"{item['label']}의 Upbit 원화 거래대금과 Binance 24시간 거래대금/모멘텀을 합쳐 계산한 개별 코인 흐름입니다.",
        ))

    upbit_volume = sum(item["krwVolume24h"] for item in upbit_metrics)
    binance_volume = sum(item["usdtVolume24h"] for item in binance_metrics)
    upbit_momentum = weighted_average([(item["changePercent24h"], item["krwVolume24h"]) for item in upbit_metrics])
    binance_momentum = weighted_average([(item["changePercent24h"], item["usdtVolume24h"]) for item in binance_metrics])
    combined_momentum = upbit_momentum * 0.55 + binance_momentum * 0.45

    traded_value_score = volume_score_krw(upbit_volume)
    price_momentum_score = momentum_score(combined_momentum)
    heat = volatility_heat([item["changePercent24h"] for item in upbit_metrics + binance_metrics])
    liquidity_trend = clamp(traded_value_score * 0.72 + price_momentum_score * 0.28)

    aggregate_snapshot = build_snapshot(
        "crypto",
        traded_value_score,
        price_momentum_score,
        heat,
        liquidity_trend,
        "코인 종합",
        "Upbit 원화 거래대금과 Binance 글로벌 거래대금/24시간 모멘텀을 합쳐 계산한 코인 종합 자금 흐름입니다.",
    )
    snapshots = [aggregate_snapshot, *individual_snapshots]

    return {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "upbit_binance_crypto_24h",
        "notes": [
            "Crypto flow uses Upbit KRW markets and Binance USDT 24h tickers.",
            "Individual coin nodes use relative volume scores across tracked coins plus 24h momentum.",
            "Investor-specific segmentation is intentionally disabled; netBuyScore carries one market-pressure value across legacy schema slots.",
        ],
        "snapshot": aggregate_snapshot,
        "snapshots": snapshots,
        "raw": {
            "upbitMarkets": upbit_metrics,
            "binanceSymbols": binance_metrics,
            "assets": asset_metrics,
            "upbitKrwVolume24h": upbit_volume,
            "binanceUsdtVolume24h": binance_volume,
            "upbitMomentum24h": upbit_momentum,
            "binanceMomentum24h": binance_momentum,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    payload = collect()
    args.raw.parent.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.raw.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    public_payload = {"updatedAt": payload["updatedAt"], "source": payload["source"], "notes": payload["notes"], "snapshot": payload["snapshot"], "snapshots": payload["snapshots"]}
    args.output.write_text(json.dumps(public_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "updatedAt": payload["updatedAt"],
        "snapshots": len(payload["snapshots"]),
        "sectors": [item["sectorId"] for item in payload["snapshots"]],
        "output": str(args.output),
        "raw": str(args.raw),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
