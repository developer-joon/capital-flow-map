#!/usr/bin/env python3
"""Collect Korea stock basket data and emit normalized Capital Flow snapshots.

This collector intentionally writes both raw-ish sector metrics and normalized UI snapshots.
Investor net-buy data is attempted through pykrx, but pykrx/KRX can fail without credentials or when KRX blocks an endpoint. In that case we keep real OHLCV/trading-value data and use one clearly marked market-pressure proxy rather than pretending to know 개인/기관/외국인 flows.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from pykrx import stock

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASKETS = ROOT / "data" / "sector-baskets.json"
DEFAULT_RAW = ROOT / "data" / "raw" / "korea-stocks.json"
DEFAULT_OUTPUT = ROOT / "public" / "data" / "capital-flow-latest.json"

NARRATIVES = {
    "semiconductor": "반도체 basket의 거래대금과 가격 모멘텀을 기준으로 계산한 실제 시장 기반 흐름입니다.",
    "secondary-battery": "2차전지 basket은 셀·소재·전기차 밸류체인의 거래대금과 가격 압력을 함께 봅니다.",
    "power-equipment": "전력기기 basket은 전력망 투자와 변압기 수요에 반응하는 유동성 흐름을 집계합니다.",
    "nuclear": "원전 basket은 원전 설계·정비·기자재와 에너지 인프라 기대를 반영합니다.",
    "defense": "방산 대표 종목들의 수급 압력과 중기 유동성 추세를 basket 단위로 집계했습니다.",
    "shipbuilding": "조선 basket은 수주 사이클, LNG선, 해양 방산 기대가 결합된 자금 흐름을 봅니다.",
    "automotive": "자동차 basket은 완성차·부품·전장 종목의 거래대금과 가격 모멘텀을 집계합니다.",
    "robotics": "로봇 basket은 자동화와 휴머노이드 기대가 반영되는 고변동 성장 테마 흐름입니다.",
    "ai": "AI/소프트웨어 basket은 인터넷·게임·소프트웨어 종목의 위험선호 회복을 반영합니다.",
    "game": "게임 basket은 대형 IP, 신작 기대, 글로벌 플랫폼 반응을 거래대금과 모멘텀으로 봅니다.",
    "entertainment": "엔터 basket은 K-pop/IP/콘텐츠 제작사의 관심도와 가격 압력을 반영합니다.",
    "cosmetics": "화장품 basket은 브랜드·ODM·수출 소비재 흐름을 basket 단위로 계산합니다.",
    "bio": "바이오 basket은 바이오 의약품·신약 기대와 변동성 열기를 함께 반영합니다.",
    "materials": "화학/소재 대표 종목의 거래대금, 모멘텀, 변동성 열기를 합산한 흐름입니다.",
    "construction": "건설/SOC 대표 종목의 거래대금과 추세를 통해 느린 경기민감 자금 흐름을 봅니다.",
    "finance": "금융주는 배당·금리 민감도가 크므로 거래대금과 중기 유동성 추세를 함께 봅니다.",
}

@dataclass
class TickerMetrics:
    ticker: str
    name: str
    latest_date: str | None
    close: float
    prev_close: float
    volume: float
    traded_value: float
    momentum_1d: float
    momentum_5d: float
    liquidity_trend: float
    volatility: float
    investor_net_buy: dict[str, float] | None
    errors: list[str]


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    if math.isnan(value) or math.isinf(value):
        return low
    return max(low, min(high, value))


def minmax_score(value: float, values: list[float], *, neutral: float = 50.0) -> float:
    clean = [v for v in values if not math.isnan(v) and not math.isinf(v)]
    if not clean:
        return neutral
    lo, hi = min(clean), max(clean)
    if abs(hi - lo) < 1e-9:
        return neutral
    return clamp((value - lo) / (hi - lo) * 100)


def momentum_score(percent: float) -> float:
    # -8% ~= 0, 0% ~= 50, +8% ~= 100. 강한 일간 급등락은 포화시킵니다.
    return clamp(50 + percent * 6.25)


def trend_score(percent: float) -> float:
    # 유동성 추세는 완만하게 반영합니다. -40% ~= 10, +40% ~= 90.
    return clamp(50 + percent)


def volatility_score(percent: float) -> float:
    # 0~8% 일간 수익률 표준편차를 0~100 열기로 매핑합니다.
    return clamp(percent * 12.5)


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def get_ticker_name(ticker: str) -> str:
    try:
        return stock.get_market_ticker_name(ticker) or ticker
    except Exception:
        return ticker


def collect_ohlcv(ticker: str, from_date: str, to_date: str) -> tuple[pd.DataFrame, list[str]]:
    errors: list[str] = []
    try:
        df = stock.get_market_ohlcv_by_date(from_date, to_date, ticker)
        if df is None or df.empty:
            errors.append("empty_ohlcv")
            return pd.DataFrame(), errors
        return df.dropna(), errors
    except Exception as exc:
        errors.append(f"ohlcv_error:{type(exc).__name__}:{exc}")
        return pd.DataFrame(), errors


def collect_investor_net_buy(ticker: str, from_date: str, to_date: str) -> tuple[dict[str, float] | None, list[str]]:
    errors: list[str] = []
    try:
        df = stock.get_market_trading_value_by_investor(from_date, to_date, ticker)
        if df is None or df.empty:
            errors.append("empty_investor_net_buy")
            return None, errors

        # pykrx versions differ: some return investors as index, some as columns.
        if "개인" in df.index:
            retail = safe_float(df.loc["개인"].sum())
            institution = safe_float(df.loc[[idx for idx in df.index if "기관" in str(idx)]].sum().sum()) if any("기관" in str(idx) for idx in df.index) else 0.0
            foreign = safe_float(df.loc[[idx for idx in df.index if "외국" in str(idx)]].sum().sum()) if any("외국" in str(idx) for idx in df.index) else 0.0
        else:
            retail = safe_float(df["개인"].sum()) if "개인" in df.columns else 0.0
            institution_cols = [col for col in df.columns if "기관" in str(col)]
            foreign_cols = [col for col in df.columns if "외국" in str(col)]
            institution = safe_float(df[institution_cols].sum().sum()) if institution_cols else 0.0
            foreign = safe_float(df[foreign_cols].sum().sum()) if foreign_cols else 0.0

        return {"retail": retail, "institution": institution, "foreign": foreign}, errors
    except Exception as exc:
        errors.append(f"investor_net_buy_error:{type(exc).__name__}:{exc}")
        return None, errors


def ticker_metrics(ticker: str, from_date: str, to_date: str) -> TickerMetrics:
    errors: list[str] = []
    name = get_ticker_name(ticker)
    ohlcv, ohlcv_errors = collect_ohlcv(ticker, from_date, to_date)
    errors.extend(ohlcv_errors)

    investor = None
    # Investor-specific net-buy is intentionally disabled for now. pykrx/KRX often requires
    # credentials for this endpoint, and showing guessed 개인/기관/외국인 flows would be misleading.
    investor_errors: list[str] = []
    errors.extend(investor_errors)

    if ohlcv.empty or len(ohlcv) < 2:
        return TickerMetrics(ticker, name, None, 0, 0, 0, 0, 0, 0, 0, 0, investor, errors)

    closes = ohlcv["종가"].astype(float)
    volumes = ohlcv["거래량"].astype(float)
    latest = ohlcv.iloc[-1]
    prev = ohlcv.iloc[-2]
    close = safe_float(latest["종가"])
    prev_close = safe_float(prev["종가"])
    volume = safe_float(latest["거래량"])
    traded_value = close * volume
    momentum_1d = ((close / prev_close) - 1) * 100 if prev_close else 0
    base_5d = safe_float(closes.iloc[-6]) if len(closes) >= 6 else safe_float(closes.iloc[0])
    momentum_5d = ((close / base_5d) - 1) * 100 if base_5d else 0

    value_series = closes * volumes
    recent = safe_float(value_series.tail(5).mean())
    prior = safe_float(value_series.iloc[:-5].tail(20).mean()) if len(value_series) > 6 else safe_float(value_series.mean())
    liquidity_trend = ((recent / prior) - 1) * 100 if prior else 0

    returns = closes.pct_change().dropna().tail(20) * 100
    volatility = safe_float(returns.std()) if len(returns) > 1 else abs(momentum_1d)

    return TickerMetrics(
        ticker=ticker,
        name=name,
        latest_date=str(ohlcv.index[-1])[:10],
        close=close,
        prev_close=prev_close,
        volume=volume,
        traded_value=traded_value,
        momentum_1d=momentum_1d,
        momentum_5d=momentum_5d,
        liquidity_trend=liquidity_trend,
        volatility=volatility,
        investor_net_buy=investor,
        errors=errors,
    )


def weighted_average(items: list[tuple[float, float]]) -> float:
    total_weight = sum(max(0.0, weight) for _, weight in items)
    if total_weight <= 0:
        return 0.0
    return sum(value * max(0.0, weight) for value, weight in items) / total_weight


def proxy_market_pressure_score(momentum: float, trend: float, volatility: float) -> dict[str, float]:
    # 실제 투자자별 수급이 없을 때 개인/기관/외국인을 따로 추정하지 않습니다.
    # 대신 가격 모멘텀, 유동성 추세, 변동성으로 만든 단일 시장 압력을 세 슬롯에 동일하게 넣어
    # 기존 프론트 score schema와 호환만 유지합니다.
    pressure = round(clamp(50 + momentum * 1.8 + trend * 0.75 - max(0.0, volatility - 4.0) * 1.2))
    return {"retail": pressure, "institution": pressure, "foreign": pressure}


def normalize_sector_metrics(sector_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    traded_values = [row["raw"]["tradedValue"] for row in sector_rows]
    for row in sector_rows:
        raw = row["raw"]
        traded_value_score = minmax_score(raw["tradedValue"], traded_values)
        price_momentum_score = clamp(momentum_score(raw["momentum1d"]) * 0.65 + momentum_score(raw["momentum5d"]) * 0.35)
        liquidity_score = trend_score(raw["liquidityTrend"])
        volatility_heat = volatility_score(raw["volatility"])

        if raw["investorNetBuyAvailable"]:
            investor_values = raw["investorNetBuy"]
            magnitudes = [abs(value) for value in investor_values.values()]
            scale = max(magnitudes) or 1
            net_buy = {key: round(clamp(50 + value / scale * 50)) for key, value in investor_values.items()}
            quality = "actual"
        else:
            net_buy = proxy_market_pressure_score(raw["momentum1d"], raw["liquidityTrend"], raw["volatility"])
            quality = "market_pressure_proxy"

        row["snapshot"] = {
            "sectorId": row["sectorId"],
            "tradedValueScore": round(traded_value_score),
            "priceMomentumScore": round(price_momentum_score),
            "netBuyScore": net_buy,
            "volatilityHeat": round(volatility_heat),
            "liquidityTrend": round(liquidity_score),
            "narrative": NARRATIVES.get(row["sectorId"], "실제 시장 데이터 기반 basket 흐름입니다."),
            "sourceQuality": {"investorNetBuy": quality},
        }
    return sector_rows


def collect(baskets_path: Path, raw_path: Path, output_path: Path, lookback_days: int, pause_seconds: float) -> dict[str, Any]:
    baskets = json.loads(baskets_path.read_text(encoding="utf-8"))
    to_dt = datetime.now(KST)
    from_dt = to_dt - timedelta(days=lookback_days)
    from_date = from_dt.strftime("%Y%m%d")
    to_date = to_dt.strftime("%Y%m%d")

    sectors: list[dict[str, Any]] = []
    all_errors: list[str] = []

    for sector_id, basket in baskets.items():
        ticker_rows: list[TickerMetrics] = []
        for ticker in basket["tickers"]:
            metrics = ticker_metrics(ticker, from_date, to_date)
            ticker_rows.append(metrics)
            all_errors.extend([f"{sector_id}:{ticker}:{err}" for err in metrics.errors])
            if pause_seconds:
                time.sleep(pause_seconds)

        usable = [row for row in ticker_rows if row.latest_date and row.traded_value > 0]
        traded_value = sum(row.traded_value for row in usable)
        momentum_1d = weighted_average([(row.momentum_1d, row.traded_value) for row in usable])
        momentum_5d = weighted_average([(row.momentum_5d, row.traded_value) for row in usable])
        liquidity_trend = weighted_average([(row.liquidity_trend, row.traded_value) for row in usable])
        volatility = weighted_average([(row.volatility, row.traded_value) for row in usable])

        investor_available = all(row.investor_net_buy is not None for row in usable) and bool(usable)
        investor_net_buy = {"retail": 0.0, "institution": 0.0, "foreign": 0.0}
        if investor_available:
            for row in usable:
                assert row.investor_net_buy is not None
                for key in investor_net_buy:
                    investor_net_buy[key] += row.investor_net_buy.get(key, 0.0)

        sectors.append(
            {
                "sectorId": sector_id,
                "name": basket.get("name", sector_id),
                "description": basket.get("description", ""),
                "tickers": [row.__dict__ for row in ticker_rows],
                "raw": {
                    "tradedValue": traded_value,
                    "momentum1d": momentum_1d,
                    "momentum5d": momentum_5d,
                    "liquidityTrend": liquidity_trend,
                    "volatility": volatility,
                    "investorNetBuyAvailable": investor_available,
                    "investorNetBuy": investor_net_buy,
                    "usableTickerCount": len(usable),
                    "tickerCount": len(ticker_rows),
                },
            }
        )

    normalized = normalize_sector_metrics(sectors)
    payload = {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "pykrx_ohlcv_market_pressure",
        "dateRange": {"from": from_date, "to": to_date},
        "notes": [
            "tradedValueScore, priceMomentumScore, volatilityHeat, liquidityTrend use real OHLCV from pykrx where available.",
            "Investor-specific retail/institution/foreign segmentation is intentionally disabled until reliable KRX investor net-buy data is available.",
            "netBuyScore currently carries a single market-pressure proxy repeated across legacy schema slots for frontend compatibility.",
        ],
        "snapshots": [row["snapshot"] for row in normalized],
        "rawSectors": normalized,
        "errors": all_errors[:100],
    }

    raw_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    public_payload = {key: payload[key] for key in ["updatedAt", "source", "dateRange", "notes", "snapshots"]}
    output_path.write_text(json.dumps(public_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baskets", type=Path, default=DEFAULT_BASKETS)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--lookback-days", type=int, default=45)
    parser.add_argument("--pause-seconds", type=float, default=0.15)
    args = parser.parse_args()

    payload = collect(args.baskets, args.raw, args.output, args.lookback_days, args.pause_seconds)
    print(json.dumps({
        "updatedAt": payload["updatedAt"],
        "snapshots": len(payload["snapshots"]),
        "output": str(args.output),
        "raw": str(args.raw),
        "errors": len(payload["errors"]),
        "marketPressureQuality": {
            item["sectorId"]: item["sourceQuality"]["investorNetBuy"] for item in payload["snapshots"]
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
