import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import sqlite3

from manufacturing_quantities import InputError

CASE = Path(__file__).resolve().parents[1] / "demo" / "receiving.json"


class HistoryTests(unittest.TestCase):
    def test_buyer_can_see_the_reason_for_a_withdrawn_preview(self):
        from manufacturing_quantities import History, Conflict

        changed = deepcopy(self.lines)
        packet = changed[0]["packet"]
        packet["as_of"] = "2026-06-02"
        packet["terms"].append(
            dict(
                packet["terms"][0],
                version="A-10",
                effective="2026-06-02",
                per_pack="10",
                multiple=1,
            )
        )
        with History(self.file) as journal:
            journal.record("D1", self.lines, recorded_at=self.start)
            self.assertEqual(journal.compare("D1", self.lines)["status"], "current")
            view = journal.compare("D1", changed)
            self.assertEqual(view["status"], "stale")
            self.assertEqual(
                view["changes"],
                [{"line": "WO-1", "fields": ["packet.as_of", "packet.terms"]}],
            )
            self.assertEqual(view["before"]["groups"][0]["result"]["received"], "48")
            self.assertEqual(view["after"]["groups"][0]["result"]["received"], "30")
            with self.assertRaisesRegex(Conflict, "packet.terms"):
                journal.check_current("D1", changed)
            journal.record("D2", changed, recorded_at=self.later, supersedes="D1")
            self.assertEqual(journal.compare("D1", self.lines)["superseded_by"], "D2")
            changed[0]["packet"]["terms"] = []
            check = journal.compare("D2", changed)
            self.assertEqual(check["after"]["code"], "missing_terms")
            self.assertEqual(check["status"], "stale")

    def test_concurrent_link_and_event_have_single_effect(self):
        from manufacturing_quantities import History, Conflict

        with History(self.file) as log:
            log.record("D1", self.lines, recorded_at=self.start)
        gate = Barrier(2)

        def race(ref):
            with History(self.file) as connection:
                gate.wait(timeout=30)
                try:
                    connection.link_order("D1", "WO-1", ref, self.lines)
                    return ref
                except Conflict:
                    return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            winners = list(filter(None, pool.map(race, ("order-1", "order-2"))))
            self.assertEqual(len(winners), 1)
            ref = winners[0]

            def receive(_):
                with History(self.file) as connection:
                    gate.wait(timeout=30)
                    return connection.append(ref, self.events[0])

            first, second = pool.map(receive, range(2))
            self.assertEqual(first, second)
        with History(self.file) as log:
            self.assertEqual(len(log.events(ref)), 1)
            self.assertEqual(log.balance(ref)["received"], "24")

    def test_unknown_profile_or_changed_result_is_not_reinterpreted(self):
        from manufacturing_quantities import History, Conflict

        with History(self.file) as log:
            saved = log.record("D1", self.lines, recorded_at=self.start)
        bad_result = deepcopy(saved)
        bad_result["plan"]["groups"][0]["result"]["received"] = "24"
        for damaged in (dict(saved, profile="quantity/future"), bad_result):
            with sqlite3.connect(self.file) as db:
                db.execute(
                    "UPDATE decisions SET body=? WHERE id='D1'", (json.dumps(damaged),)
                )
            db.close()
            with History(self.file) as log, self.assertRaises(Conflict):
                log.replay("D1")

    def test_a_permission_reference_cannot_be_rebound_to_changed_demand(self):
        from manufacturing_quantities import History, Conflict

        lines = self.lines + [{**deepcopy(self.lines[0]), "id": "WO-2"}]
        grant = {"scope": deepcopy(lines), "reference": "grant-1", "by": "buyer-A"}
        with History(self.file) as log:
            log.record("D1", lines, recorded_at=self.start, authorization=grant)
            for relabel in [
                dict(grant, by="buyer-B"),
                dict(grant, scope=deepcopy(lines[::-1])),
            ]:
                with self.assertRaises(Conflict):
                    log.record(
                        "D2",
                        relabel["scope"],
                        recorded_at=self.later,
                        authorization=relabel,
                    )
            with self.assertRaises(Conflict):
                log.replay("D2")

    def setUp(self):
        data = json.loads(CASE.read_text("utf-8"))
        self.lines = data["lines"]
        self.events = data["events"]
        self.start = "2026-06-01T08:00:00Z"
        self.later = "2026-06-02T09:00:00Z"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "saved decisions.sqlite3"

    def test_correction_keeps_original_and_rejects_stale_preview(self):
        from manufacturing_quantities import History, Conflict

        changed = deepcopy(self.lines)
        rule = changed[0]["packet"]["terms"][0]
        rule.update(version="A-10", per_pack="10", multiple=1)
        with History(self.file) as log:
            old = log.record("D1", self.lines, recorded_at=self.start)
            self.assertEqual(old["plan"]["groups"][0]["result"]["received"], "48")
            self.assertEqual(log.record("D1", self.lines, recorded_at=self.start), old)
            with self.assertRaises(Conflict):
                log.record("D1", changed, recorded_at=self.start)
            with self.assertRaisesRegex(Conflict, "stale"):
                log.link_order("D1", "WO-1", "PO-1/1", changed)
            new = log.record("D2", changed, recorded_at=self.later, supersedes="D1")
            self.assertEqual(new["plan"]["groups"][0]["result"]["received"], "30")
            with self.assertRaisesRegex(Conflict, "superseded"):
                log.link_order("D1", "WO-1", "PO-1/1", self.lines)
            log.link_order("D2", "WO-1", "PO-1/1", changed)
        with History(self.file) as log:
            self.assertEqual(log.replay("D1"), old)
            self.assertEqual(log.replay("D2"), new)
            with self.assertRaises(Conflict):
                log.record("D3", changed, recorded_at=self.later, supersedes="D1")

    def test_receipt_retries_and_historical_stock(self):
        from manufacturing_quantities import History, Conflict

        with History(self.file) as log:
            log.record("D1", self.lines, recorded_at=self.start)
            log.link_order("D1", "WO-1", "PO-1/1", self.lines)
            first = log.append("PO-1/1", self.events[0])
            self.assertEqual(
                (first["received"], first["held"], first["usable"]), ("24", "6", "18")
            )
        with History(self.file) as log:
            log.link_order("D1", "WO-1", "PO-1/1", self.lines)
            self.assertEqual(log.append("PO-1/1", self.events[0]), first)
            with self.assertRaises(Conflict):
                log.append("PO-1/1", {**self.events[0], "packs": 1})
            changed = deepcopy(self.lines)
            changed[0]["packet"]["terms"][0].update(version="A-10", per_pack="10")
            log.record("D2", changed, recorded_at=self.later, supersedes="D1")
            for event in self.events[1:]:
                log.append("PO-1/1", event)
            final = log.balance("PO-1/1")
            self.assertEqual(log.balance("PO-1/1", as_of=self.events[0]["at"]), first)
            self.assertEqual(final["received"], "48")
            self.assertEqual(final["returned"], "12")
            self.assertEqual(final["net"], "36")
            self.assertEqual(final["usable"], "36")
            self.assertEqual(final["open_packs"], 0)
            self.assertEqual(final["receipts"][1]["lot"], "LT2")
            self.assertEqual(final["receipts"][1]["usable"], "12")
            with self.assertRaises(InputError):
                log.append(
                    "PO-1/1", {**self.events[-1], "event_id": "X2", "quantity": "13"}
                )
            self.assertEqual(log.balance("PO-1/1"), final)
            self.assertEqual(len(log.events("PO-1/1")), 4)

    def test_no_purchase_or_review_cannot_be_linked(self):
        from manufacturing_quantities import History, Conflict

        with History(self.file) as log:
            self.lines[0].pop("coverage")
            self.lines[0]["packet"]["quantity"] = "0"
            log.record("D1", self.lines, recorded_at=self.start)
            with self.assertRaises(Conflict):
                log.link_order("D1", "WO-1", "PO-1/1", self.lines)
            self.lines[0]["packet"]["terms"] = []
            log.record("D2", self.lines, recorded_at=self.start)
            with self.assertRaises(Conflict):
                log.link_order("D2", "WO-1", "PO-1/1", self.lines)

    def test_revoked_consolidation_blocks_link(self):
        from manufacturing_quantities import History, Conflict

        lines = self.lines + [{**deepcopy(self.lines[0]), "id": "WO-2"}]
        approval = {"scope": deepcopy(lines), "reference": "CA", "by": "buyer"}
        with History(self.file) as log:
            log.record("D1", lines, recorded_at=self.start, authorization=approval)
            with self.assertRaises(Conflict):
                log.link_order("D1", "WO-1", "PO-1/1", lines)
            log.link_order("D1", "WO-1", "PO-1/1", lines, authorization=approval)
            log.record("D2", lines, recorded_at=self.later)
            with self.assertRaises(Conflict):
                log.link_order("D2", "WO-2", "PO-2/1", lines)
