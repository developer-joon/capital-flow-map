from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "scripts" / "build-capital-flow-json.py"


def load_builder():
    spec = importlib.util.spec_from_file_location("build_capital_flow_json_for_test", BUILDER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class BuildCapitalFlowJsonTest(unittest.TestCase):
    def test_build_health_report_marks_stale_collectors_with_warnings(self):
        builder = load_builder()
        now = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
        raw_sources = {
            "crypto": {"updatedAt": "2026-06-14T11:30:00+00:00", "snapshots": [{}, {}, {}]},
            "macro": {"updatedAt": "2026-06-09T12:00:00+00:00", "snapshots": [{}]},
            "realestate": {"updatedAt": "2026-06-14T10:00:00+00:00", "raw": {"mode": "automated_market_proxy"}},
        }

        health = builder.build_health_report(
            raw_sources,
            snapshot_count=32,
            validation_errors=[],
            validation_warnings=[],
            now=now,
        )

        self.assertFalse(health["ok"])
        self.assertEqual(health["snapshotCount"], 32)
        self.assertTrue(health["collectors"]["crypto"]["ok"])
        self.assertFalse(health["collectors"]["macro"]["ok"])
        self.assertEqual(health["collectors"]["realestate"]["mode"], "automated_market_proxy")
        self.assertIn("macro stale", " ".join(health["warnings"]))


if __name__ == "__main__":
    unittest.main()
