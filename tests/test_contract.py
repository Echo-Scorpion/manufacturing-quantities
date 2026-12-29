"""Consumer acceptance, independent of the CLI's packet checker."""

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def packet(name):
    return json.loads((ROOT / "examples" / name / "input.json").read_text("utf8"))


def answer(name):
    return json.loads((ROOT / "expected" / (name + ".json")).read_text("utf8"))


class Contract(unittest.TestCase):
    def test_wire_decoder_cannot_return_rounded_metadata(self):
        from manufacturing_quantities import decode, InputError

        self.assertEqual(
            decode('{"quantity":"9007199254740993"}')["quantity"], "9007199254740993"
        )
        for data in [
            '{"multiple":9007199254740993}',
            '{"multiple":2.0}',
            '{"n":1,"n":2}',
            '{"bad":',
            "[] []",
        ]:
            with self.subTest(data=data), self.assertRaises(InputError):
                decode(data)

    def test_original_packets_answers_and_checker_are_unchanged(self):
        from hashlib import sha256

        evidence = (ROOT / "tests/starter.sha256").read_text("ascii").splitlines()
        self.assertEqual(len(evidence), 31)
        for entry in evidence:
            digest, name = entry.split("  ", 1)
            with self.subTest(original=name):
                self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), digest)

    def test_all_examples_keep_response_types_and_exact_conservation(self):
        from fractions import Fraction
        from manufacturing_quantities import calculate

        paths = sorted((ROOT / "expected").glob("*.json"))
        self.assertGreaterEqual(len(paths), 30)
        for path in paths:
            with self.subTest(case=path.stem):
                view = calculate(packet(path.stem))
                self.assertEqual(
                    json.dumps(view, sort_keys=True),
                    json.dumps(answer(path.stem), sort_keys=True),
                )
                if view["status"] == "sized":
                    self.assertEqual(
                        Fraction(view["received"]) - Fraction(view["required"]),
                        Fraction(view["overage"]),
                    )

    def test_buyer_can_explain_each_extra_piece(self):
        from manufacturing_quantities import preview

        name = "01-pairs-of-boxes"
        view = preview(packet(name))
        self.assertEqual(view["result"], answer(name))
        self.assertEqual(
            view["explanation"]["overage"],
            {
                "whole": "11",
                "minimum": "0",
                "multiple": "12",
            },
        )
        self.assertEqual(view["explanation"]["previous_legal"], "24")
