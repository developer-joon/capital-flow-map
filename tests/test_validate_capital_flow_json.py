import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = ROOT / "scripts" / "validate-capital-flow-json.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_capital_flow_json", VALIDATOR_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ValidateCapitalFlowJsonTest(unittest.TestCase):
    def valid_payload(self):
        return {
            "updatedAt": "2026-06-14T10:00:34+09:00",
            "source": "unit-test",
            "snapshots": [
                {
                    "sectorId": "semiconductor",
                    "tradedValueScore": 80,
                    "priceMomentumScore": 70,
                    "netBuyScore": {"retail": 60, "institution": 60, "foreign": 60},
                    "volatilityHeat": 20,
                    "liquidityTrend": 75,
                    "narrative": "test narrative",
                },
                {
                    "sectorId": "crypto",
                    "tradedValueScore": 50,
                    "priceMomentumScore": 55,
                    "netBuyScore": {"retail": 52, "institution": 52, "foreign": 52},
                    "volatilityHeat": 35,
                    "liquidityTrend": 49,
                    "narrative": "test narrative",
                },
            ],
        }

    def test_accepts_valid_payload(self):
        validator = load_validator()
        result = validator.validate_payload(self.valid_payload(), min_snapshots=2)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.snapshot_count, 2)

    def test_rejects_duplicate_sector_ids(self):
        validator = load_validator()
        payload = self.valid_payload()
        payload["snapshots"][1]["sectorId"] = "semiconductor"
        result = validator.validate_payload(payload, min_snapshots=2)
        self.assertIn("duplicate sectorId: semiconductor", result.errors)

    def test_rejects_score_outside_zero_to_hundred(self):
        validator = load_validator()
        payload = self.valid_payload()
        payload["snapshots"][0]["tradedValueScore"] = 101
        result = validator.validate_payload(payload, min_snapshots=2)
        self.assertIn("semiconductor.tradedValueScore must be between 0 and 100", result.errors)

    def test_rejects_nan_score(self):
        validator = load_validator()
        payload = self.valid_payload()
        payload["snapshots"][0]["liquidityTrend"] = float("nan")
        result = validator.validate_payload(payload, min_snapshots=2)
        self.assertIn("semiconductor.liquidityTrend must be finite", result.errors)

    def test_cli_exits_nonzero_for_invalid_file(self):
        validator = load_validator()
        payload = self.valid_payload()
        payload["snapshots"] = []
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "capital-flow-latest.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            exit_code = validator.main([str(path), "--min-snapshots", "1"])
        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
