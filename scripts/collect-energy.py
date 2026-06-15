#!/usr/bin/env python3
"""Collect energy market flow from Yahoo Finance.

Energy sector combines oil, gas, uranium/nuclear and broad energy equity pressure.
It does not attempt investor-type segmentation; it emits one market-pressure value
through the legacy netBuyScore slots for frontend compatibility.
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
DEFAULT_RAW = ROOT / "data" / "raw" / "energy.json"
DEFAULT_OUTPUT = ROOT / "public" / "data" / "energy-snapshot.json"

SYMBOLS = {
    "wti": {"symbol": "CL=F", "label": "WTI Crude Oil", "weight": 0.28},
    "brent": {"symbol": "BZ=F", "label": "Brent Crude Oil", "weight": 0.24},
    "gas": {"symbol": "NG=F", "label": "Natural Gas", "weight": 0.16},
    "uranium": {"symbol": "URA", "label": "Uranium/Nuclear ETF", "weight": 0.18},
    "energy_equity": {"symbol": "XLE", "label": "US Energy ETF", "weight": 0.14},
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
    volumes = quote.get("volume") or []
    rows = []
    for index, (ts, close) in enumerate(zip(timestamps, closes)):
        if close is None:
            continue
        volume = volumes[index] if index < len(volumes) and volumes[index] is not None else 0
        rows.append((int(ts), float(close), float(volume)))
    if len(rows) < 2:
        raise RuntimeError(f"Not enough close data for {symbol}")
    return {"symbol": symbol, "meta": result.get("meta", {}), "rows": rows}


def percent_change(rows: list[tuple[int, float, float]], offset: int) -> float:
    start = rows[offset][1] if len(rows) > abs(offset) else rows[0][1]
    end = rows[-1][1]
    return 0.0 if start == 0 else (end / start - 1) * 100


def volatility(rows: list[tuple[int, float, float]]) -> float:
    values = [price for _, price, _ in rows]
    returns = [(values[i] / values[i - 1] - 1) * 100 for i in range(1, len(values)) if values[i - 1] != 0]
    if len(returns) < 2:
        return abs(returns[0]) if returns else 0.0
    return statistics.pstdev(returns[-20:])


def volume_trend(rows: list[tuple[int, float, float]]) -> float:
    volumes = [volume for _, _, volume in rows if volume > 0]
    if len(volumes) < 8:
        return 0.0
    recent = statistics.mean(volumes[-5:])
    base = statistics.mean(volumes[-25:-5]) if len(volumes) >= 25 else statistics.mean(volumes[:-5])
    return 0.0 if base == 0 else (recent / base - 1) * 100


def score_from_change(percent: float, sensitivity: float = 5.0) -> float:
    return clamp(50 + percent * sensitivity)


def weighted(items: list[tuple[float, float]]) -> float:
    total = sum(weight for _, weight in items)
    if total <= 0:
        return 0.0
    return sum(value * weight for value, weight in items) / total


def build_snapshot(sector_id: str, metrics_subset: dict[str, dict[str, Any]], narrative: str) -> dict[str, Any]:
    weights = [(m["weight"], m) for m in metrics_subset.values()]
    short_momentum = weighted([(score_from_change(m["change5d"], 4.6), weight) for weight, m in weights])
    medium_momentum = weighted([(score_from_change(m["change1m"], 3.2), weight) for weight, m in weights])
    volume_pressure = weighted([(score_from_change(m["volumeTrend"], 0.75), weight) for weight, m in weights])
    heat = weighted([(clamp(m["volatility20d"] * 12), weight) for weight, m in weights])

    traded_value_score = clamp(volume_pressure * 0.55 + short_momentum * 0.45)
    price_momentum_score = clamp(short_momentum * 0.72 + medium_momentum * 0.28)
    liquidity_trend = clamp(volume_pressure * 0.38 + medium_momentum * 0.62)
    pressure = round(clamp(traded_value_score * 0.34 + price_momentum_score * 0.46 + liquidity_trend * 0.2 - max(0, heat - 75) * 0.08))

    return {
        "sectorId": sector_id,
        "tradedValueScore": round(traded_value_score),
        "priceMomentumScore": round(price_momentum_score),
        "netBuyScore": {"retail": pressure, "institution": pressure, "foreign": pressure},
        "volatilityHeat": round(heat),
        "liquidityTrend": round(liquidity_trend),
        "narrative": narrative,
        "sourceQuality": {"marketPressure": "yahoo_energy_proxy"},
    }


def collect() -> dict[str, Any]:
    metrics: dict[str, dict[str, Any]] = {}
    for key, info in SYMBOLS.items():
        chart = fetch_chart(info["symbol"])
        rows = chart["rows"]
        metrics[key] = {
            "symbol": chart["symbol"],
            "label": info["label"],
            "weight": info["weight"],
            "latest": rows[-1][1],
            "change1d": percent_change(rows, -2),
            "change5d": percent_change(rows, -6),
            "change1m": percent_change(rows, -22),
            "volatility20d": volatility(rows),
            "volumeTrend": volume_trend(rows),
        }

    snapshot = build_snapshot(
        "energy",
        metrics,
        "WTI, Brent, 천연가스, 우라늄/원전, 에너지 ETF 흐름을 합쳐 계산한 글로벌 에너지 자금 압력입니다.",
    )
    commodity_snapshots = [
        build_snapshot(
            "commodity.oil",
            {"wti": metrics["wti"], "brent": metrics["brent"], "energy_equity": metrics["energy_equity"]},
            "WTI와 Brent 원유, 에너지 ETF 흐름을 합쳐 계산한 원유 자금 압력입니다.",
        ),
        build_snapshot(
            "commodity.natural-gas",
            {"gas": metrics["gas"]},
            "천연가스 선물 가격 모멘텀과 거래량 추세로 계산한 천연가스 자금 압력입니다.",
        ),
        build_snapshot(
            "commodity.uranium",
            {"uranium": metrics["uranium"]},
            "우라늄/원전 ETF 흐름으로 계산한 우라늄·원전 테마 자금 압력입니다.",
        ),
    ]
    snapshots = [snapshot, *commodity_snapshots]

    return {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "yahoo_energy_markets",
        "notes": [
            "Energy flow uses Yahoo Finance WTI, Brent, natural gas, uranium ETF, and broad energy ETF data.",
            "Commodity child nodes split the aggregate energy signal into oil, natural gas, and uranium/nuclear snapshots.",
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
