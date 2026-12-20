"""Pure unit tests for the documented public STREAM 5000 historical API.

No EcoFlow keys, network or Home Assistant runtime are needed.
"""

import importlib.util
from pathlib import Path
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components/ecoflow_cloud/devices/public/stream_5000_history.py"
)
spec = importlib.util.spec_from_file_location("stream_5000_history", MODULE_PATH)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TestStream5000History(unittest.TestCase):
    def test_all_seven_official_metrics(self):
        self.assertEqual(len(module.HISTORY_METRICS), 7)
        for metric, code in module.HISTORY_METRICS.items():
            with self.subTest(metric=metric):
                request = module.history_request(
                    "ES22TEST0001", metric, "2026-10-01 00:00:00", "2026-10-01 23:59:59"
                )
                self.assertEqual(request["sn"], "ES22TEST0001")
                self.assertEqual(request["params"]["code"], code)
                self.assertEqual(request["params"]["beginTime"], "2026-10-01 00:00:00")

    def test_signature_canonicalization(self):
        request = module.history_request(
            "ES22TEST0001",
            "solar_generation",
            "2026-10-01 00:00:00",
            "2026-10-01 23:59:59",
        )
        self.assertEqual(
            module.flatten_sign_params(request),
            "params.beginTime=2026-10-01 00:00:00"
            "&params.code=BKW3_SYSTEM-Pro_App-SOLAR-PAGE1-PAGE2-SOLAR-ENERGY-FLOW-"
            "bigvalue_subpage_energy_from_sys-DAY-MASTER_DATA"
            "&params.endTime=2026-10-01 23:59:59"
            "&sn=ES22TEST0001",
        )

    def test_signature_nested_list_and_booleans(self):
        self.assertEqual(
            module.flatten_sign_params({"sn": "ES21TEST", "params": {"switch": True, "values": [2, False]}}),
            "params.switch=true&params.values[0]=2&params.values[1]=false&sn=ES21TEST",
        )

    def test_rejects_unknown_metric(self):
        with self.assertRaises(ValueError):
            module.history_request("ES21TEST", "random", "2026-10-01 00:00:00", "2026-10-02 00:00:00")

    def test_rejects_invalid_time_range(self):
        with self.assertRaises(ValueError):
            module.history_request(
                "ES22TEST", "grid_energy", "2026-10-02 00:00:00", "2026-10-01 00:00:00"
            )

    def test_rejects_non_stream_serial(self):
        with self.assertRaises(ValueError):
            module.history_request(
                "BK31TEST", "grid_energy", "2026-10-01 00:00:00", "2026-10-02 00:00:00"
            )

    def test_vendor_response_nested_and_extra_preservation(self):
        response = {
            "data": {
                "code": "0",
                "message": "Success",
                "data": [
                    {"indexName": "master_data", "indexValue": 5670, "unit": "wh", "extra": "1"},
                    {"indexName": "master_data", "indexValue": 15, "unit": "wh", "extra": "2"},
                ],
            }
        }
        self.assertEqual(module.history_records(response), [
            {"index_name": "master_data", "value": 5670, "unit": "wh", "extra": "1"},
            {"index_name": "master_data", "value": 15, "unit": "wh", "extra": "2"},
        ])

    def test_preserves_string_precision_and_unlabelled_battery_extras(self):
        response = {"data": [
            {"indexName": "master_data", "indexValue": "3.510000000", "unit": "%"},
            {"indexName": "master_data", "indexValue": 14, "unit": "wh", "extra": "2"},
        ]}
        records = module.history_records(response)
        self.assertEqual(records[0]["value"], "3.510000000")
        self.assertEqual(records[1]["extra"], "2")
        self.assertEqual(records[1]["unit"], "wh")

    def test_empty_or_malformed_response(self):
        self.assertEqual(module.history_records({"data": {}}), [])
        self.assertEqual(module.history_records({}), [])


if __name__ == "__main__":
    unittest.main()
