from __future__ import annotations

import importlib.util
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENERGY_COLLECTOR = ROOT / "scripts" / "collect-energy.py"


def load_energy_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("collect_energy_for_test", ENERGY_COLLECTOR)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EnergyCollectorTest(unittest.TestCase):
    def test_collect_emits_aggregate_and_individual_commodity_snapshots(self):
        module = load_energy_module()

        def fake_fetch_chart(symbol: str, range_: str = "3mo", interval: str = "1d"):
            # 30 rows are enough for 1d/5d/1m momentum and volume trend.
            base_by_symbol = {
                "CL=F": 80.0,
                "BZ=F": 84.0,
                "NG=F": 3.0,
                "URA": 30.0,
                "XLE": 92.0,
            }
            base = base_by_symbol[symbol]
            rows = []
            for index in range(30):
                price = base * (1 + index * 0.003)
                volume = 1_000_000 + index * 10_000
                rows.append((1_700_000_000 + index * 86_400, price, volume))
            return {"symbol": symbol, "meta": {}, "rows": rows}

        setattr(module, "fetch_chart", fake_fetch_chart)
        payload = module.collect()

        snapshots = payload.get("snapshots")
        self.assertIsInstance(snapshots, list)
        self.assertEqual(
            {snapshot["sectorId"] for snapshot in snapshots},
            {"energy", "commodity.oil", "commodity.natural-gas", "commodity.uranium"},
        )
        self.assertEqual(payload["snapshot"]["sectorId"], "energy")

        for snapshot in snapshots:
            with self.subTest(snapshot=snapshot["sectorId"]):
                self.assertIn("tradedValueScore", snapshot)
                self.assertIn("priceMomentumScore", snapshot)
                self.assertIn("liquidityTrend", snapshot)
                self.assertIn("netBuyScore", snapshot)
                self.assertIn("narrative", snapshot)
                self.assertLessEqual(0, snapshot["tradedValueScore"])
                self.assertLessEqual(snapshot["tradedValueScore"], 100)
                self.assertLessEqual(0, snapshot["priceMomentumScore"])
                self.assertLessEqual(snapshot["priceMomentumScore"], 100)


if __name__ == "__main__":
    unittest.main()
