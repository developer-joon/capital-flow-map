#!/usr/bin/env python3
"""Build a real-estate sector snapshot from a manual/semiautomated CSV.

Real-estate data updates slowly and public APIs differ by license and cadence.
This collector fixes the frontend schema first. Replace data/realestate-indicators.csv
with Korea Real Estate Board, MOLIT transaction, BOK rate, or internal values later.
"""
from __future__ import annotations

import argparse
import csv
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
DEFAULT_INPUT = ROOT / "data" / "realestate-indicators.csv"
DEFAULT_RAW = ROOT / "data" / "raw" / "realestate.json"
DEFAULT_OUTPUT = ROOT / "public" / "data" / "realestate-snapshot.json"
SYMBOLS = {
    "reit_infra": {"symbol": "329200.KS", "label": "TIGER 리츠부동산인프라", "weight": 0.42},
    "construction_etf": {"symbol": "117700.KS", "label": "KODEX 건설", "weight": 0.28},
    "us10y": {"symbol": "^TNX", "label": "US 10Y Yield", "weight": 0.16},
    "usdkrw": {"symbol": "KRW=X", "label": "USD/KRW", "weight": 0.14},
}


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    if math.isnan(value) or math.isinf(value):
        return low
    return max(low, min(high, value))


def as_float(row: dict[str, str], key: str, default: float = 0.0) -> float:
    try:
        value = row.get(key, "")
        if value == "":
            return default
        return float(value)
    except Exception:
        return default


def read_latest(path: Path) -> dict[str, str]:
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise RuntimeError(f"No rows in {path}")
    rows.sort(key=lambda row: row.get("date", ""))
    return rows[-1]


def score_from_change(percent: float, sensitivity: float) -> float:
    return clamp(50 + percent * sensitivity)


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


def weighted(items: list[tuple[float, float]]) -> float:
    total = sum(weight for _, weight in items)
    if total <= 0:
        return 0.0
    return sum(value * weight for value, weight in items) / total


def build_snapshot(
    traded_value_score: float,
    price_momentum_score: float,
    liquidity_trend: float,
    volatility_heat: float,
    narrative: str,
    source_quality: str,
) -> dict[str, Any]:
    pressure = round(clamp(traded_value_score * 0.34 + price_momentum_score * 0.34 + liquidity_trend * 0.32 - max(0, volatility_heat - 70) * 0.08))
    return {
        "sectorId": "realestate",
        "tradedValueScore": round(clamp(traded_value_score)),
        "priceMomentumScore": round(clamp(price_momentum_score)),
        "netBuyScore": {"retail": pressure, "institution": pressure, "foreign": pressure},
        "volatilityHeat": round(clamp(volatility_heat)),
        "liquidityTrend": round(clamp(liquidity_trend)),
        "narrative": narrative,
        "sourceQuality": {"marketPressure": source_quality},
    }


def collect_market_proxy() -> dict[str, Any]:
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

    reit = metrics["reit_infra"]
    construction = metrics["construction_etf"]
    us10y = metrics["us10y"]
    usdkrw = metrics["usdkrw"]
    risky_assets = [(reit, 0.6), (construction, 0.4)]
    short_momentum = weighted([(score_from_change(metric["change5d"], 7.0), weight) for metric, weight in risky_assets])
    medium_momentum = weighted([(score_from_change(metric["change1m"], 4.8), weight) for metric, weight in risky_assets])
    volume_pressure = weighted([(score_from_change(metric["volumeTrend"], 0.75), weight) for metric, weight in risky_assets])
    rate_drag = score_from_change(-(us10y["change1m"]), 1.4)
    fx_drag = score_from_change(-(usdkrw["change1m"]), 2.0)
    heat = clamp(weighted([(reit["volatility20d"] * 12, 0.48), (construction["volatility20d"] * 10, 0.32), (us10y["volatility20d"] * 4, 0.2)]))

    traded_value_score = clamp(volume_pressure * 0.5 + short_momentum * 0.32 + rate_drag * 0.18)
    price_momentum_score = clamp(short_momentum * 0.58 + medium_momentum * 0.32 + fx_drag * 0.1)
    liquidity_trend = clamp(medium_momentum * 0.44 + volume_pressure * 0.26 + rate_drag * 0.3)
    snapshot = build_snapshot(
        traded_value_score,
        price_momentum_score,
        liquidity_trend,
        heat,
        "리츠/부동산인프라 ETF, 건설 ETF, 미국 10년물 금리, USD/KRW를 조합해 계산한 무인증 부동산 시장 proxy입니다.",
        "yahoo_realestate_market_proxy",
    )
    return {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "yahoo_realestate_market_proxy",
        "notes": [
            "Real-estate flow uses Yahoo Finance 329200.KS, 117700.KS, ^TNX, and KRW=X as a no-auth market proxy.",
            "This is not official transaction/price-index data; it is a listed-market proxy until MOLIT/Korea Real Estate Board/BOK data is connected.",
            "Investor-specific segmentation is disabled; netBuyScore carries one market-pressure value across legacy schema slots.",
        ],
        "snapshot": snapshot,
        "raw": {"mode": "automated_market_proxy", "metrics": metrics},
    }


def collect_csv_fallback(input_path: Path) -> dict[str, Any]:
    row = read_latest(input_path)
    transaction_change = as_float(row, "transaction_volume_change_pct")
    sale_change = as_float(row, "apartment_sale_price_change_pct")
    jeonse_change = as_float(row, "jeonse_price_change_pct")
    rate_pressure = clamp(as_float(row, "rate_pressure_score", 50))
    sentiment = clamp(as_float(row, "sentiment_score", 50))

    traded_value_score = clamp(score_from_change(transaction_change, 2.4) * 0.72 + sentiment * 0.28)
    price_momentum_score = clamp(score_from_change(sale_change, 8.0) * 0.68 + score_from_change(jeonse_change, 5.0) * 0.32)
    liquidity_trend = clamp(score_from_change(transaction_change, 1.4) * 0.42 + sentiment * 0.28 + (100 - rate_pressure) * 0.3)
    volatility_heat = clamp(abs(sale_change) * 12 + abs(jeonse_change) * 8 + max(0, rate_pressure - 60) * 0.6)
    pressure = round(clamp(traded_value_score * 0.34 + price_momentum_score * 0.34 + liquidity_trend * 0.32 - max(0, volatility_heat - 70) * 0.08))

    snapshot = {
        "sectorId": "realestate",
        "tradedValueScore": round(traded_value_score),
        "priceMomentumScore": round(price_momentum_score),
        "netBuyScore": {"retail": pressure, "institution": pressure, "foreign": pressure},
        "volatilityHeat": round(volatility_heat),
        "liquidityTrend": round(liquidity_trend),
        "narrative": "거래량 변화율, 매매/전세 가격 변화율, 금리 압력, 심리 지표를 CSV로 입력해 계산한 부동산 자금 흐름입니다.",
        "sourceQuality": {"marketPressure": "manual_csv_realestate_indicators"},
    }

    return {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "manual_csv_realestate_indicators",
        "notes": [
            "Real-estate flow is currently built from data/realestate-indicators.csv.",
            "The default row is a neutral seed, not live market data; replace it with Korea Real Estate Board, MOLIT, BOK, or internal values.",
            "Investor-specific segmentation is disabled; netBuyScore carries one market-pressure value across legacy schema slots.",
        ],
        "snapshot": snapshot,
        "raw": {"mode": "csv_fallback", "input": str(input_path), "row": row},
    }


def collect(input_path: Path = DEFAULT_INPUT, prefer_market_proxy: bool = True) -> dict[str, Any]:
    if prefer_market_proxy:
        try:
            return collect_market_proxy()
        except Exception as error:
            fallback = collect_csv_fallback(input_path)
            fallback["notes"] = [
                f"Automated Yahoo real-estate market proxy failed; fell back to CSV input. Error: {error}",
                *fallback["notes"],
            ]
            fallback["raw"]["fallbackReason"] = str(error)
            return fallback
    return collect_csv_fallback(input_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    payload = collect(args.input)
    args.raw.parent.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.raw.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    args.output.write_text(json.dumps({"updatedAt": payload["updatedAt"], "source": payload["source"], "notes": payload["notes"], "snapshot": payload["snapshot"]}, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "updatedAt": payload["updatedAt"],
        "sectorId": payload["snapshot"]["sectorId"],
        "tradedValueScore": payload["snapshot"]["tradedValueScore"],
        "priceMomentumScore": payload["snapshot"]["priceMomentumScore"],
        "output": str(args.output),
        "raw": str(args.raw),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
