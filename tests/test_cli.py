"""Batch verification shares interpreter startup only, never purchase policy."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CALCULATORS = ([sys.executable, "-B", "app.py"], ["node", "cli.mjs"])


class Adapters(unittest.TestCase):
    def test_batch_never_pools_and_preserves_reviews(self):
        original = ROOT / "examples/01-pairs-of-boxes/input.json"
        p = json.loads(original.read_text("utf8"))
        p["quantity"] = "12"
        with tempfile.TemporaryDirectory(prefix="order packets ") as tmp:
            f = Path(tmp) / "input.json"
            f.write_text(json.dumps(p), encoding="utf-8-sig")
            for cmd in CALCULATORS:
                with self.subTest(command=cmd):
                    check = subprocess.run(
                        [
                            *cmd,
                            "--batch",
                            tmp,
                            ROOT / "examples/06-conversion-absent",
                            tmp,
                        ],
                        capture_output=True,
                        cwd=ROOT,
                        timeout=60,
                    )
                    self.assertEqual(check.returncode, 0, check.stderr)
                    rows = list(map(json.loads, check.stdout.splitlines()))
                    self.assertEqual(
                        [x.get("received") for x in rows], ["24", None, "24"]
                    )
                    self.assertEqual(
                        rows[1], {"status": "review", "code": "missing_conversion"}
                    )
                    self.assertEqual(rows[0], rows[2])

    def test_no_partial_output_on_malformed_batch(self):
        valid = ROOT / "examples/01-pairs-of-boxes"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            for raw in (b'{"quantity":"1","quantity":"2"}', b"\xff", b" " * 1_048_577):
                path.write_bytes(raw)
                for cmd in CALCULATORS:
                    with self.subTest(command=cmd, size=len(raw)):
                        result = subprocess.run(
                            [*cmd, "--batch", valid, tmp],
                            capture_output=True,
                            cwd=ROOT,
                            timeout=60,
                        )
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, b"")
                        self.assertIn(b"packet 2", result.stderr)
                        self.assertEqual(path.read_bytes(), raw)
