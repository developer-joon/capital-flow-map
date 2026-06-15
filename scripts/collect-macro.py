#!/usr/bin/env python3
"""Collect macro risk-off data for the gold-dollar sector.

Data source: Yahoo Finance chart endpoint. The output maps USD/KRW, gold, DXY,
US 10Y yield, and KOSPI movement into the shared Capital Flow snapshot schema.
This is a risk-off/safe-haven proxy, not investor-type segmentation.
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
DEFAULT_RAW = ROOT / "data" / "raw" / "macro.json"
DEFAULT_OUTPUT = ROOT / "public" / "data" / "macro-snapshot.json"

SYMBOLS = {
    "usdkrw": {"symbol": "KRW=X", "label": "USD/KRW"},
    "gold": {"symbol": "GC=F", "label": "Gold Futures"},
    "dxy": {"symbol": "DX-Y.NYB", "label": "US Dollar Index"},
    "us10y": {"symbol": "^TNX", "label": "US 10Y Yield"},
    "kospi": {"symbol": "^KS11", "label": "KOSPI"},
}


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    if math.isnan(value) or math.isinf(value):
        return low
    return max(low, min(high, value))


def request_json(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "capital-flow-map/0.1"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_chart(symbol: str, range_: str = "3mo", interval: str = "1d") -> dict[str, Any]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol, safe='')}?range={range_}&interval={interval}"
    data = request_json(url)
    result = (data.get("chart", {}).get("result") or [None])[0]
    if not result:
        raise RuntimeError(f"Yahoo chart returned no result for {symbol}")
    quote = (result.get("indicators", {}).get("quote") or [{}])[0]
    timestamps = result.get("timestamp") or []
    closes = quote.get("close") or []
    rows = [(ts, float(close)) for ts, close in zip(timestamps, closes) if close is not None]
    if len(rows) < 2:
        raise RuntimeError(f"Not enough close data for {symbol}")
    return {
        "symbol": symbol,
        "meta": result.get("meta", {}),
        "closes": rows,
    }


def percent_change(closes: list[tuple[int, float]], offset: int) -> float:
    if len(closes) <= abs(offset):
        start = closes[0][1]
    else:
        start = closes[offset][1]
    end = closes[-1][1]
    if start == 0:
        return 0.0
    return (end / start - 1) * 100


def volatility(closes: list[tuple[int, float]]) -> float:
    values = [price for _, price in closes]
    returns = [(values[i] / values[i - 1] - 1) * 100 for i in range(1, len(values)) if values[i - 1] != 0]
    if len(returns) < 2:
        return abs(returns[0]) if returns else 0.0
    return statistics.pstdev(returns[-20:])


def score_from_change(percent: float, sensitivity: float = 8.0) -> float:
    return clamp(50 + percent * sensitivity)


def build_snapshot_from_pressures(
    sector_id: str,
    short_pressure: float,
    medium_pressure: float,
    heat: float,
    narrative: str,
) -> dict[str, Any]:
    traded_value_score = clamp(short_pressure * 0.62 + medium_pressure * 0.38)
    price_momentum_score = clamp(short_pressure * 0.7 + medium_pressure * 0.3)
    liquidity_trend = clamp(medium_pressure)
    pressure = round(clamp(price_momentum_score * 0.46 + traded_value_score * 0.34 + liquidity_trend * 0.2 - max(0, heat - 70) * 0.1))

    return {
        "sectorId": sector_id,
        "tradedValueScore": round(traded_value_score),
        "priceMomentumScore": round(price_momentum_score),
        "netBuyScore": {"retail": pressure, "institution": pressure, "foreign": pressure},
        "volatilityHeat": round(heat),
        "liquidityTrend": round(liquidity_trend),
        "narrative": narrative,
        "sourceQuality": {"marketPressure": "yahoo_macro_risk_off_proxy"},
    }


def build_directional_snapshot(sector_id: str, metric: dict[str, Any], short_sensitivity: float, medium_sensitivity: float, narrative: str) -> dict[str, Any]:
    short_pressure = score_from_change(metric["change5d"], short_sensitivity)
    medium_pressure = score_from_change(metric["change1m"], medium_sensitivity)
    heat = clamp(metric["volatility20d"] * 14)
    return build_snapshot_from_pressures(sector_id, short_pressure, medium_pressure, heat, narrative)


def collect() -> dict[str, Any]:
    series = {key: fetch_chart(info["symbol"]) for key, info in SYMBOLS.items()}
    metrics: dict[str, dict[str, Any]] = {}
    for key, chart in series.items():
        closes = chart["closes"]
        metrics[key] = {
            "symbol": chart["symbol"],
            "label": SYMBOLS[key]["label"],
            "latest": closes[-1][1],
            "change1d": percent_change(closes, -2),
            "change5d": percent_change(closes, -6),
            "change1m": percent_change(closes, -22),
            "volatility20d": volatility(closes),
        }

    # Safe-haven pressure: won weakness, gold strength, dollar strength, yield stress, and KOSPI weakness.
    usdkrw = metrics["usdkrw"]
    gold = metrics["gold"]
    dxy = metrics["dxy"]
    us10y = metrics["us10y"]
    kospi = metrics["kospi"]

    short_pressure = (
        score_from_change(usdkrw["change5d"], 5.5) * 0.28
        + score_from_change(gold["change5d"], 6.0) * 0.24
        + score_from_change(dxy["change5d"], 6.0) * 0.18
        + score_from_change(us10y["change5d"], 2.2) * 0.12
        + score_from_change(-kospi["change5d"], 4.5) * 0.18
    )
    medium_pressure = (
        score_from_change(usdkrw["change1m"], 3.8) * 0.28
        + score_from_change(gold["change1m"], 4.2) * 0.24
        + score_from_change(dxy["change1m"], 4.2) * 0.18
        + score_from_change(us10y["change1m"], 1.4) * 0.12
        + score_from_change(-kospi["change1m"], 3.2) * 0.18
    )
    heat = clamp((usdkrw["volatility20d"] * 16 + gold["volatility20d"] * 10 + dxy["volatility20d"] * 12 + kospi["volatility20d"] * 8) / 4)
    snapshot = build_snapshot_from_pressures(
        "gold-dollar",
        short_pressure,
        medium_pressure,
        heat,
        "USD/KRW, 금 가격, 달러지수, 미국 10년물 금리, KOSPI 약세를 합쳐 계산한 안전자산 자금 압력입니다.",
    )
    macro_snapshots = [
        build_directional_snapshot(
            "macro.usdkrw",
            usdkrw,
            5.5,
            3.8,
            "달러/원 환율 상승 압력으로 계산한 원화 약세·달러 선호 신호입니다.",
        ),
        build_directional_snapshot(
            "macro.gold",
            gold,
            6.0,
            4.2,
            "금 선물 가격 모멘텀으로 계산한 안전자산 선호 신호입니다.",
        ),
        build_directional_snapshot(
            "bond.us10y",
            us10y,
            2.2,
            1.4,
            "미국 10년물 금리 상승 압력으로 계산한 금리 스트레스 신호입니다.",
        ),
        build_directional_snapshot(
            "macro.dxy",
            dxy,
            6.0,
            4.2,
            "달러지수 상승 모멘텀으로 계산한 글로벌 달러 선호 신호입니다.",
        ),
    ]
    snapshots = [snapshot, *macro_snapshots]

    return {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "yahoo_macro_risk_off",
        "notes": [
            "Gold-dollar flow is a safe-haven/risk-off proxy from Yahoo Finance chart data.",
            "Macro child nodes split the aggregate signal into USD/KRW, gold, US 10Y yield, and DXY snapshots.",
            "Investor-specific segmentation is disabled; netBuyScore carries one market-pressure value across legacy schema slots.",
        ],
        "snapshot": snapshot,
        "snapshots": snapshots,
        "raw": metrics,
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
    args.output.write_text(json.dumps({"updatedAt": payload["updatedAt"], "source": payload["source"], "notes": payload["notes"], "snapshot": payload["snapshot"], "snapshots": payload["snapshots"]}, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "updatedAt": payload["updatedAt"],
        "snapshots": len(payload["snapshots"]),
        "sectors": [snapshot["sectorId"] for snapshot in payload["snapshots"]],
        "output": str(args.output),
        "raw": str(args.raw),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
