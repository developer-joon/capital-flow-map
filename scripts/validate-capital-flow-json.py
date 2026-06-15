#!/usr/bin/env python3
"""Validate the frontend capital-flow JSON before publishing it.

The validator is intentionally dependency-free so it can run from local cron,
GitHub Actions, or a small server without extra setup.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

SCORE_FIELDS = ("tradedValueScore", "priceMomentumScore", "volatilityHeat", "liquidityTrend")
INVESTOR_FIELDS = ("retail", "institution", "foreign")


@dataclass(frozen=True)
class ValidationResult:
    errors: list[str]
    warnings: list[str]
    snapshot_count: int

    @property
    def ok(self) -> bool:
        return not self.errors


def is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_score(value: Any, path: str, errors: list[str]) -> None:
    if not is_finite_number(value):
        errors.append(f"{path} must be finite")
        return
    if value < 0 or value > 100:
        errors.append(f"{path} must be between 0 and 100")


def validate_payload(payload: Any, min_snapshots: int = 1) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(payload, dict):
        return ValidationResult(["payload must be an object"], warnings, 0)

    updated_at = payload.get("updatedAt")
    if not isinstance(updated_at, str) or not updated_at.strip():
        errors.append("updatedAt is required")

    source = payload.get("source")
    if not isinstance(source, str) or not source.strip():
        errors.append("source is required")

    snapshots = payload.get("snapshots")
    if not isinstance(snapshots, list):
        return ValidationResult(errors + ["snapshots must be an array"], warnings, 0)

    if len(snapshots) < min_snapshots:
        errors.append(f"snapshots must contain at least {min_snapshots} items")

    seen_sector_ids: set[str] = set()
    for index, snapshot in enumerate(snapshots):
        if not isinstance(snapshot, dict):
            errors.append(f"snapshots[{index}] must be an object")
            continue

        sector_id = snapshot.get("sectorId")
        sector_label = sector_id if isinstance(sector_id, str) and sector_id else f"snapshots[{index}]"
        if not isinstance(sector_id, str) or not sector_id.strip():
            errors.append(f"snapshots[{index}].sectorId is required")
        elif sector_id in seen_sector_ids:
            errors.append(f"duplicate sectorId: {sector_id}")
        else:
            seen_sector_ids.add(sector_id)

        narrative = snapshot.get("narrative")
        if not isinstance(narrative, str) or not narrative.strip():
            warnings.append(f"{sector_label}.narrative is empty")

        for field in SCORE_FIELDS:
            validate_score(snapshot.get(field), f"{sector_label}.{field}", errors)

        net_buy = snapshot.get("netBuyScore")
        if not isinstance(net_buy, dict):
            errors.append(f"{sector_label}.netBuyScore must be an object")
        else:
            for field in INVESTOR_FIELDS:
                validate_score(net_buy.get(field), f"{sector_label}.netBuyScore.{field}", errors)

    return ValidationResult(errors, warnings, len(snapshots))


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate capital-flow-latest.json")
    parser.add_argument("path", type=Path)
    parser.add_argument("--min-snapshots", type=int, default=1)
    args = parser.parse_args(argv)

    try:
        payload = load_json(args.path)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "errors": [f"invalid JSON: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 1
    except OSError as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)], "warnings": []}, ensure_ascii=False, indent=2))
        return 1

    result = validate_payload(payload, min_snapshots=args.min_snapshots)
    print(json.dumps({
        "ok": result.ok,
        "snapshotCount": result.snapshot_count,
        "errors": result.errors,
        "warnings": result.warnings,
    }, ensure_ascii=False, indent=2))
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
