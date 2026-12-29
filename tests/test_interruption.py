"""Real child exits on either side of a commit. Only a temporary journal is used."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from manufacturing_quantities import History

ROOT = Path(__file__).resolve().parents[1]
CRASH = r"""
from contextlib import contextmanager
import json, os, sys
from pathlib import Path
from manufacturing_quantities import History

db, action, when=sys.argv[1:]
data=json.loads(Path("demo/receiving.json").read_text("utf8"))
class Interrupted(History):
    @contextmanager
    def _write(self):
        with super()._write():
            yield
            if when=="before":
                os._exit(71)
        os._exit(72)

with Interrupted(db) as journal:
    if action=="record":
        journal.record("decision",data["lines"],recorded_at="2026-06-01T08:00:00Z")
    elif action=="link":
        journal.link_order("decision","WO-1","po/1",data["lines"])
    else:
        journal.append("po/1",data["events"][0])
"""


class Recovery(unittest.TestCase):
    def test_restart_around_commit(self):
        from manufacturing_quantities import Conflict

        data = json.loads((ROOT / "demo/receiving.json").read_text("utf8"))
        lines = data["lines"]
        receipt = data["events"][0]
        for when, exit_code in [("before", 71), ("after", 72)]:
            with tempfile.TemporaryDirectory() as folder:
                db = Path(folder) / "interrupted.sqlite"
                for action in ("record", "link", "receipt"):
                    with self.subTest(when=when, action=action):
                        process = subprocess.run(
                            [sys.executable, "-B", "-c", CRASH, str(db), action, when],
                            cwd=ROOT,
                            timeout=60,
                            capture_output=True,
                        )
                        self.assertEqual(process.returncode, exit_code, process.stderr)
                        with History(db) as log:
                            if action == "record":
                                if when == "before":
                                    with self.assertRaises(Conflict):
                                        log.replay("decision")
                                else:
                                    self.assertEqual(
                                        log.replay("decision")["lines"], lines
                                    )
                                saved = log.record(
                                    "decision",
                                    lines,
                                    recorded_at="2026-06-01T08:00:00Z",
                                )
                                self.assertEqual(saved, log.replay("decision"))
                            elif action == "link":
                                if when == "before":
                                    with self.assertRaises(Conflict):
                                        log.order("po/1")
                                else:
                                    self.assertEqual(
                                        log.order("po/1")["result"]["received"], "48"
                                    )
                                group = log.link_order(
                                    "decision", "WO-1", "po/1", lines
                                )
                                self.assertEqual(group, log.order("po/1"))
                                with self.assertRaises(Conflict):
                                    log.link_order("decision", "WO-1", "po/2", lines)
                            else:
                                self.assertEqual(
                                    log.events("po/1"),
                                    [] if when == "before" else [receipt],
                                )
                                log.append("po/1", receipt)
                                self.assertEqual(log.events("po/1"), [receipt])
                                self.assertEqual(log.balance("po/1")["usable"], "18")
