#!/usr/bin/env python3
"""Build the frontend capital-flow JSON from available collectors.

Current MVP:
- Korea stock sector baskets via pykrx OHLCV
- Crypto sector via Upbit + Binance 24h tickers
- Gold-dollar sector via Yahoo Finance macro/risk-off data
- Energy sector via Yahoo Finance commodity/energy ETF data
- Real-estate sector via manual/semiautomated CSV indicators

Each collector emits the shared snapshot schema. This wrapper merges them into
public/data/capital-flow-latest.json so the frontend has one stable fetch target.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
KOREA_COLLECTOR = ROOT / "scripts" / "collect-korea-stocks.py"
CRYPTO_COLLECTOR = ROOT / "scripts" / "collect-crypto.py"
MACRO_COLLECTOR = ROOT / "scripts" / "collect-macro.py"
ENERGY_COLLECTOR = ROOT / "scripts" / "collect-energy.py"
REALESTATE_COLLECTOR = ROOT / "scripts" / "collect-realestate.py"
VALIDATOR = ROOT / "scripts" / "validate-capital-flow-json.py"
MARKET_UNIVERSE = ROOT / "data" / "market-universe.json"
DISPLAY_POLICY = ROOT / "data" / "display-policy.json"
DEFAULT_OUTPUT = ROOT / "public" / "data" / "capital-flow-latest.json"
DEFAULT_RAW = ROOT / "data" / "raw" / "capital-flow-latest.raw.json"
DEFAULT_HEALTH = ROOT / "public" / "data" / "capital-flow-health.json"
STALE_HOURS = {
    "koreaStocks": 72,
    "crypto": 6,
    "macro": 96,
    "energy": 96,
    "realestate": 96,
}


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise RuntimeError(f"Expected JSON object: {path}")
    return payload


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=KST)
    return parsed.astimezone(timezone.utc)


def count_source_snapshots(payload: Any) -> int:
    if not isinstance(payload, dict):
        return 0
    snapshots = payload.get("snapshots")
    if isinstance(snapshots, list):
        return len(snapshots)
    if isinstance(payload.get("snapshot"), dict):
        return 1
    return 0


def build_health_report(
    raw_sources: dict[str, Any],
    snapshot_count: int,
    validation_errors: list[str],
    validation_warnings: list[str],
    now: datetime | None = None,
) -> dict[str, Any]:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    collectors: dict[str, dict[str, Any]] = {}
    warnings = list(validation_warnings)
    errors = list(validation_errors)

    for name, payload in raw_sources.items():
        updated_at = payload.get("updatedAt") if isinstance(payload, dict) else None
        parsed = parse_datetime(updated_at)
        max_age_hours = STALE_HOURS.get(name, 24)
        age_hours = None if parsed is None else round((current - parsed).total_seconds() / 3600, 2)
        stale = parsed is None or (age_hours is not None and age_hours > max_age_hours)
        if parsed is None:
            warnings.append(f"{name} missing or invalid updatedAt")
        elif stale:
            warnings.append(f"{name} stale: age {age_hours}h exceeds {max_age_hours}h")

        raw = payload.get("raw") if isinstance(payload, dict) else None
        collectors[name] = {
            "ok": not stale,
            "updatedAt": updated_at,
            "ageHours": age_hours,
            "maxAgeHours": max_age_hours,
            "snapshots": count_source_snapshots(payload),
        }
        if isinstance(raw, dict) and "mode" in raw:
            collectors[name]["mode"] = raw["mode"]
        if isinstance(raw, dict) and "fallbackReason" in raw:
            collectors[name]["fallbackReason"] = raw["fallbackReason"]

    return {
        "ok": not errors and not warnings,
        "generatedAt": current.isoformat(timespec="seconds"),
        "snapshotCount": snapshot_count,
        "collectors": collectors,
        "errors": errors,
        "warnings": warnings,
    }


def validate_before_publish(payload: dict[str, Any], min_snapshots: int):
    validator = load_module("validate_capital_flow_json", VALIDATOR)
    result = validator.validate_payload(payload, min_snapshots=min_snapshots)
    if not result.ok:
        raise RuntimeError("capital-flow JSON validation failed: " + "; ".join(result.errors))
    return result


def build(output: Path = DEFAULT_OUTPUT, raw: Path = DEFAULT_RAW, health: Path = DEFAULT_HEALTH, pause_seconds: float = 0.15, min_snapshots: int = 8) -> dict[str, Any]:
    korea = load_module("collect_korea_stocks", KOREA_COLLECTOR)
    crypto = load_module("collect_crypto", CRYPTO_COLLECTOR)
    macro = load_module("collect_macro", MACRO_COLLECTOR)
    energy = load_module("collect_energy", ENERGY_COLLECTOR)
    realestate = load_module("collect_realestate", REALESTATE_COLLECTOR)

    korea_payload = korea.collect(
        korea.DEFAULT_BASKETS,
        ROOT / "data" / "raw" / "korea-stocks.json",
        ROOT / "public" / "data" / "korea-stocks-snapshots.json",
        45,
        pause_seconds,
    )
    crypto_payload = crypto.collect()
    macro_payload = macro.collect()
    energy_payload = energy.collect()
    realestate_payload = realestate.collect()

    crypto_snapshots = crypto_payload.get("snapshots", [crypto_payload["snapshot"]])
    macro_snapshots = macro_payload.get("snapshots", [macro_payload["snapshot"]])
    energy_snapshots = energy_payload.get("snapshots", [energy_payload["snapshot"]])
    snapshots = [
        *korea_payload["snapshots"],
        *crypto_snapshots,
        *macro_snapshots,
        *energy_snapshots,
        realestate_payload["snapshot"],
    ]
    market_universe = read_json(MARKET_UNIVERSE)
    display_policy = read_json(DISPLAY_POLICY)
    live_sector_ids = {item["sectorId"] for item in snapshots}
    universe_nodes = market_universe.get("nodes", [])
    live_universe_nodes = [node for node in universe_nodes if isinstance(node, dict) and node.get("id") in live_sector_ids]

    payload = {
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "pykrx_ohlcv_market_pressure+upbit_binance_crypto_24h+yahoo_macro_risk_off+yahoo_energy_markets+yahoo_realestate_market_proxy",
        "dateRange": korea_payload.get("dateRange"),
        "universe": {
            "version": market_universe.get("version"),
            "totalNodes": len(universe_nodes) if isinstance(universe_nodes, list) else 0,
            "liveNodes": len(live_universe_nodes),
            "candidateNodes": max(0, (len(universe_nodes) if isinstance(universe_nodes, list) else 0) - len(live_universe_nodes)),
            "liveSectorIds": sorted(live_sector_ids),
        },
        "displayPolicy": display_policy,
        "nodeMetadata": live_universe_nodes,
        "notes": [
            "Korea stock sectors use pykrx OHLCV/trading-value based market-pressure snapshots.",
            "Crypto uses Upbit KRW markets and Binance USDT 24h tickers.",
            "Gold-dollar uses Yahoo Finance USD/KRW, gold, DXY, US10Y, and KOSPI risk-off data.",
            "Energy uses Yahoo Finance WTI, Brent, natural gas, uranium ETF, and broad energy ETF data.",
            "Real-estate uses a Yahoo Finance no-auth market proxy from 329200.KS, 117700.KS, ^TNX, and KRW=X; CSV remains as fallback.",
            "Market universe can grow beyond currently rendered nodes; displayPolicy keeps the wall-display map readable by selecting top movers plus pinned anchors.",
            "Investor-specific retail/institution/foreign segmentation is disabled until reliable investor net-buy data is available.",
        ],
        "snapshots": snapshots,
    }
    raw_sources = {
        "koreaStocks": korea_payload,
        "crypto": crypto_payload,
        "macro": macro_payload,
        "energy": energy_payload,
        "realestate": realestate_payload,
    }
    raw_payload = {
        **payload,
        "rawSources": raw_sources,
    }

    validation_result = validate_before_publish(payload, min_snapshots=min_snapshots)
    health_payload = build_health_report(
        raw_sources,
        snapshot_count=len(snapshots),
        validation_errors=validation_result.errors,
        validation_warnings=validation_result.warnings,
    )
    atomic_write_json(output, payload)
    atomic_write_json(raw, raw_payload)
    atomic_write_json(health, health_payload)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--health", type=Path, default=DEFAULT_HEALTH)
    parser.add_argument("--pause-seconds", type=float, default=0.15)
    parser.add_argument("--min-snapshots", type=int, default=8)
    args = parser.parse_args()

    payload = build(args.output, args.raw, args.health, args.pause_seconds, args.min_snapshots)
    print(json.dumps({
        "updatedAt": payload["updatedAt"],
        "source": payload["source"],
        "snapshots": len(payload["snapshots"]),
        "sectors": [item["sectorId"] for item in payload["snapshots"]],
        "universe": payload.get("universe"),
        "output": str(args.output),
        "raw": str(args.raw),
        "health": str(args.health),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
