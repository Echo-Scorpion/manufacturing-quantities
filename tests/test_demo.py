"""Acceptance from the buyer's point of view, also run against the installed wheel."""

import json
from pathlib import Path
import subprocess
import sys
import unittest


class BuyerJourney(unittest.TestCase):
    def test_buyer_handoff(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-m", "demo", "--json"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        proof = json.loads(result.stdout)
        self.assertEqual(proof["first"]["whole_packs"], 3)
        self.assertEqual(proof["first"]["order_packs"], 4)
        self.assertEqual(
            proof["excess"], {"whole": "11", "minimum": "0", "multiple": "12"}
        )
        self.assertEqual(proof["boundary"], [2, 4])
        self.assertEqual(proof["held_for_review"], "missing_conversion")
        self.assertEqual(proof["independent"], ["24", "24"])
        self.assertEqual(proof["authorized"], ["24"])
        self.assertEqual(proof["stale"], True)
        self.assertEqual(proof["revised"], "30")
        self.assertEqual(proof["replayed"], proof["first"])
        self.assertEqual(proof["first_usable"], "18")
        self.assertEqual(proof["net"], "36")
        self.assertEqual(proof["events"], 4)
        self.assertEqual(proof["adjustment"]["display"], "-2.36")
        self.assertEqual(proof["measured"], "39/2")
