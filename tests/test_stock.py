from pathlib import Path
import json
import unittest

from manufacturing_quantities import InputError, plan

ROOT = Path(__file__).resolve().parents[1]


class StockTests(unittest.TestCase):
    def setUp(self):
        case = json.loads((ROOT / "demo/receiving.json").read_text())
        self.lines = case["lines"]
        self.group = plan(self.lines)["groups"][0]
        self.r, self.c, self.r2, self.x = case["events"]

    def test_reject_over_receipt_and_invalid_actions(self):
        from manufacturing_quantities import replay_stock

        for events in [
            [self.c],
            [self.r, {**self.c, "quantity": "7"}],
            [self.r, {**self.c, "unit": "M"}],
            [{**self.r, "packs": 5}],
            [{**self.r, "held": "0.01"}],
            [self.r, {**self.r, "held": "0"}],
            [self.r, self.r2, self.c],
            [self.r, {**self.x, "receipt_id": "R1", "from": "held"}],
        ]:
            with self.subTest(events=events), self.assertRaises(InputError):
                replay_stock(self.group, events)
        ret = {**self.x, "receipt_id": "R1", "from": "held", "quantity": "3"}
        result = replay_stock(self.group, [self.r, ret, self.r])
        self.assertEqual(
            (result["held"], result["usable"], result["net"]), ("3", "18", "21")
        )

    def test_weight_requires_measurement_and_explicit_units(self):
        from manufacturing_quantities import replay_stock

        self.lines[0].pop("coverage")
        p = self.lines[0]["packet"] = json.loads(
            (ROOT / "examples/26-nominal-weight/input.json").read_text()
        )
        group = plan(self.lines)["groups"][0]
        a = {
            **self.r,
            "packs": 1,
            "held": "0",
            "measured": {"quantity": "9400", "unit": "G"},
        }
        b = {**self.r2, "packs": 1, "measured": {"quantity": "10.1", "unit": "KG"}}
        with self.assertRaises(InputError):
            replay_stock(group, [self.r])
        with self.assertRaises(InputError):
            replay_stock(group, [a])
        a["measured"]["conversion"] = p["conversion"]
        self.assertEqual(replay_stock(group, [a, b])["received"], "39/2")
        self.assertEqual(replay_stock(group, [a, b])["variance"], "-1/2")

    def test_cutting_boundary_never_rounds(self):
        from manufacturing_quantities import cut_dimension

        self.assertEqual(
            cut_dimension("999", "MM", "MM"),
            {"status": "dimension", "ticks": 999000, "unit": "mm"},
        )
        self.assertEqual(
            cut_dimension("999.0001", "MM", "MM")["code"], "unrepresentable_dimension"
        )
        self.assertEqual(cut_dimension("1", "M", "MM")["code"], "missing_conversion")
        self.assertEqual(cut_dimension("1", "EA", "MM")["code"], "dimension_mismatch")
        self.assertEqual(cut_dimension("1", "IN", "IN")["ticks"], 1000)
