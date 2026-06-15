from __future__ import annotations

import importlib.util
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MACRO_COLLECTOR = ROOT / "scripts" / "collect-macro.py"


def load_macro_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("collect_macro_for_test", MACRO_COLLECTOR)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MacroCollectorTest(unittest.TestCase):
    def test_collect_emits_aggregate_and_individual_macro_snapshots(self):
        module = load_macro_module()

        def fake_fetch_chart(symbol: str, range_: str = "3mo", interval: str = "1d"):
            base_by_symbol = {
                "KRW=X": 1370.0,
                "GC=F": 2400.0,
                "DX-Y.NYB": 103.0,
                "^TNX": 4.2,
                "^KS11": 2800.0,
            }
            base = base_by_symbol[symbol]
            closes = []
            for index in range(30):
                price = base * (1 + index * 0.002)
                closes.append((1_700_000_000 + index * 86_400, price))
            return {"symbol": symbol, "meta": {}, "closes": closes}

        setattr(module, "fetch_chart", fake_fetch_chart)
        payload = module.collect()

        snapshots = payload.get("snapshots")
        self.assertIsInstance(snapshots, list)
        self.assertEqual(
            {snapshot["sectorId"] for snapshot in snapshots},
            {"gold-dollar", "macro.usdkrw", "macro.gold", "bond.us10y", "macro.dxy"},
        )
        self.assertEqual(payload["snapshot"]["sectorId"], "gold-dollar")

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
