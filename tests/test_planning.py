import copy
import json
from pathlib import Path
import unittest

from manufacturing_quantities import InputError

ROOT = Path(__file__).resolve().parents[1]


def line(key, qty="12", case="01-pairs-of-boxes"):
    packet = json.loads((ROOT / "examples" / case / "input.json").read_text("utf8"))
    packet["quantity"] = qty
    return {
        "id": key,
        "site": "P1",
        "need_by": "2026-06-12",
        "demand_revision": "BOM-2",
        "supply_revision": "ST-7",
        "packet": packet,
    }


def authorization(lines):
    return {"reference": "CON-2", "by": "Buyer", "scope": copy.deepcopy(lines)}


class Planning(unittest.TestCase):
    def test_malformed_lines_cannot_hide_behind_a_business_hold(self):
        from manufacturing_quantities import Conflict, History, plan

        lines = [line("L1"), line("L2")]
        grant = authorization(lines)
        lines[1]["packet"]["terms"][0]["multiple"] = 0
        with self.assertRaises(InputError):
            plan(lines, authorization=grant)
        lines[0]["packet"]["quantity"] = "-1"
        with self.assertRaises(InputError):
            plan(lines)
        with History(":memory:") as log:
            with self.assertRaises(InputError):
                log.record("D1", lines, recorded_at="2026-06-01T09:00:00Z")
            with self.assertRaises(Conflict):
                log.replay("D1")
            lines[1]["packet"]["terms"][0]["multiple"] = 2
            saved = log.record("D1", lines, recorded_at="2026-06-01T09:00:00Z")
            self.assertEqual(saved["plan"]["code"], "negative_demand")
            self.assertEqual(log.replay("D1"), saved)
        lines[0]["packet"].update(quantity="12", terms=[])
        lines[0]["coverage"] = False
        with self.assertRaises(InputError):
            plan(lines)

    def test_malformed_authorization_evidence_is_an_input_error(self):
        from manufacturing_quantities import plan

        lines = [line("L1"), line("L2")]
        grant = authorization(lines)
        grant["scope"][1]["packet"]["terms"][0]["multiple"] = 0
        with self.assertRaises(InputError):
            plan(lines, authorization=grant)
        with self.assertRaises(InputError):
            plan(lines, authorization={**grant, "scope": True})

    def test_handoff_cannot_require_fractional_physical_pieces(self):
        from manufacturing_quantities import calculate, plan

        case = json.loads((ROOT / "demo/fractional.json").read_text("utf8"))
        row = case["line"]
        self.assertEqual(calculate(row["packet"]), case["arithmetic"])
        self.assertEqual(plan([row]), case["plan"])
        row["packet"]["terms"][0]["multiple"] = 2
        self.assertEqual(plan([row])["groups"][0]["result"]["received"], "2")

    def test_extreme_consolidation_holds_instead_of_narrowing(self):
        from manufacturing_quantities import plan

        base = line("base", "1")
        base["packet"]["unit"] = "MM"
        base["packet"]["stock_unit"] = "M"
        base["packet"]["terms"][0]["stock_unit"] = "M"
        lines = []
        for prime in range(1009, 2500):
            if any(prime % d == 0 for d in range(2, 51)):
                continue
            row = copy.deepcopy(base)
            row["id"] = str(prime)
            row["packet"]["conversion"] = dict(
                source="MM", target="M", numerator=1, denominator=prime
            )
            lines.append(row)
        self.assertEqual(
            plan(lines, authorization=authorization(lines)),
            {"status": "review", "code": "quantity_out_of_range"},
        )
        self.assertEqual(len(plan(lines)["groups"]), len(lines))

    def test_no_implicit_consolidation(self):
        from manufacturing_quantities import plan

        lines = [line("L1"), line("L2")]
        before = copy.deepcopy(lines)
        view = plan(lines)
        self.assertEqual(
            [g["result"]["received"] for g in view["groups"]], ["24", "24"]
        )
        self.assertIsNone(view["authorization"])
        approved = plan(lines, authorization=authorization(lines))
        self.assertEqual(
            approved["authorization"], {"reference": "CON-2", "by": "Buyer"}
        )
        self.assertEqual(len(approved["groups"]), 1)
        self.assertEqual(approved["groups"][0]["result"]["received"], "24")
        self.assertEqual(approved["groups"][0]["lines"], ["L1", "L2"])
        self.assertEqual(lines, before)

    def test_stale_or_partial_permission_never_authorizes(self):
        from manufacturing_quantities import plan

        lines = [line("L1"), line("L2")]
        auth = authorization(lines)
        for alternative in [
            lines[:1],
            list(reversed(lines)),
            [*lines, line("L3")],
            [line("L1"), line("L2", "13")],
            [line("L1"), {**line("L2"), "demand_revision": "BOM-3"}],
        ]:
            with self.subTest(alternative=alternative):
                self.assertEqual(
                    plan(alternative, authorization=auth),
                    {"status": "review", "code": "authorization_mismatch"},
                )
        with self.assertRaises(InputError):
            plan(lines, authorization=True)
        with self.assertRaises(InputError):
            plan([lines[0], lines[0]])
        with self.assertRaises(InputError):
            plan([{**lines[0], "authorization": auth}, lines[1]])

    def test_authorization_cannot_override_incompatible_scope(self):
        from manufacturing_quantities import plan

        for change in ("site", "need_by", "supplier", "per_pack", "supply_revision"):
            lines = [line("L1"), line("L2")]
            other = lines[1]
            if change == "supplier":
                other["packet"]["terms"][0]["supplier"] = other["packet"][
                    "supplier"
                ] = "B"
            elif change == "per_pack":
                other["packet"]["terms"][0]["per_pack"] = "6"
            else:
                other[change] = "2026-06-13" if change == "need_by" else "X"
            self.assertEqual(
                plan(lines, authorization=authorization(lines))["code"],
                "incompatible_demand",
            )

    def test_coverage_evidence_is_checked_before_buying(self):
        from manufacturing_quantities import plan

        demand = line("L1", "25")
        demand["coverage"] = {
            "builds": "5",
            "per_build": "4",
            "yield": "0.8",
            "on_time": "0",
            "late": "0",
        }
        group = plan([demand])["groups"][0]
        self.assertEqual(group["result"]["order_packs"], 4)
        self.assertEqual(group["explanation"]["sources"][0]["gross"], "25")
        demand["coverage"].update(on_time="23", late="2")
        self.assertEqual(plan([demand])["code"], "coverage_mismatch")
        demand["packet"]["quantity"] = "0"
        self.assertEqual(plan([demand])["groups"][0]["result"]["order_packs"], 0)

    def test_hold_the_batch_on_a_missing_mapping(self):
        from manufacturing_quantities import plan

        lines = [line("one"), line("two", "10", "06-conversion-absent")]
        self.assertEqual(
            plan(lines),
            {"status": "review", "line": "two", "code": "missing_conversion"},
        )
