from __future__ import annotations

import importlib.util
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REALESTATE_COLLECTOR = ROOT / "scripts" / "collect-realestate.py"


def load_realestate_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("collect_realestate_for_test", REALESTATE_COLLECTOR)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RealEstateCollectorTest(unittest.TestCase):
    def test_collect_uses_automated_market_proxy_before_csv_fallback(self):
        module = load_realestate_module()

        def fake_fetch_chart(symbol: str, range_: str = "3mo", interval: str = "1d"):
            base_by_symbol = {
                "329200.KS": 10000.0,
                "117700.KS": 3000.0,
                "^TNX": 4.2,
                "KRW=X": 1370.0,
            }
            base = base_by_symbol[symbol]
            rows = []
            for index in range(30):
                price = base * (1 + index * 0.002)
                volume = 100_000 + index * 1_000
                rows.append((1_700_000_000 + index * 86_400, price, volume))
            return {"symbol": symbol, "meta": {}, "rows": rows}

        setattr(module, "fetch_chart", fake_fetch_chart)
        payload = module.collect()

        self.assertEqual(payload["source"], "yahoo_realestate_market_proxy")
        self.assertEqual(payload["snapshot"]["sectorId"], "realestate")
        self.assertEqual(payload["snapshot"]["sourceQuality"]["marketPressure"], "yahoo_realestate_market_proxy")
        self.assertEqual(payload["raw"]["mode"], "automated_market_proxy")
        self.assertNotIn("neutral seed", " ".join(payload["notes"]).lower())
        self.assertLessEqual(0, payload["snapshot"]["tradedValueScore"])
        self.assertLessEqual(payload["snapshot"]["tradedValueScore"], 100)
        self.assertLessEqual(0, payload["snapshot"]["priceMomentumScore"])
        self.assertLessEqual(payload["snapshot"]["priceMomentumScore"], 100)
        self.assertIn("netBuyScore", payload["snapshot"])


if __name__ == "__main__":
    unittest.main()
