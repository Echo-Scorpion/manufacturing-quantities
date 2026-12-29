"""Append-only evidence for the local integration pilot. No ERP operations."""

from contextlib import contextmanager
import json
import sqlite3

from .exact import label, require, loads
from .planning import canonical, plan
from .stock import replay_stock, timestamp

PROFILE = "manufacturing-quantities/1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    supersedes TEXT UNIQUE REFERENCES decisions(id),
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS consolidation_grants (
    reference TEXT PRIMARY KEY,
    first_decision TEXT NOT NULL REFERENCES decisions(id)
);
CREATE TABLE IF NOT EXISTS orders (
    ref TEXT PRIMARY KEY,
    decision TEXT NOT NULL REFERENCES decisions(id),
    group_id TEXT NOT NULL,
    UNIQUE(decision, group_id)
);
CREATE TABLE IF NOT EXISTS linked_demand (
    site TEXT NOT NULL, line TEXT NOT NULL, ref TEXT NOT NULL REFERENCES orders(ref),
    PRIMARY KEY(site,line)
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, ref TEXT NOT NULL REFERENCES orders(ref),
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS order_events ON events(ref,seq);
"""


class Conflict(ValueError):
    """Reuse prior evidence or repair the source. No new effect was recorded."""


def _changes(original, current):
    """Show changed evidence fields without copying authorization secrets to messages."""
    before = {line["id"]: line for line in original}
    after = {line["id"]: line for line in current}
    changes = []
    if list(before) != list(after):
        changes.append({"line": None, "fields": ["line_ids_or_order"]})
    for key in before:
        if key not in after:
            continue
        left, right = before[key], after[key]
        changed: list[str] = []
        for field in sorted(left.keys() | right.keys()):
            if (
                field == "packet"
                and type(left[field]) is dict
                and type(right[field]) is dict
            ):
                a, b = left[field], right[field]
                changed.extend(
                    "packet." + k
                    for k in sorted(a.keys() | b.keys())
                    if k not in a or k not in b or canonical(a[k]) != canonical(b[k])
                )
            elif (
                field not in left
                or field not in right
                or canonical(left[field]) != canonical(right[field])
            ):
                changed.append(field)
        if changed:
            changes.append({"line": key, "fields": changed})
    return changes


class History:
    """Local SQLite evidence journal. Use a separate instance per connection."""

    def __init__(self, path):
        self._db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self._db.close()

    @contextmanager
    def _write(self):
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise

    def _one(self, query, *params):
        return self._db.execute(query, params).fetchone()

    def record(
        self, decision_id, lines, *, recorded_at, authorization=None, supersedes=None
    ):
        """Freeze the actual inputs and outcome. A correction gets its own identity."""
        label(decision_id, "decision_id")
        timestamp(recorded_at, "recorded_at")
        if supersedes is not None:
            label(supersedes, "supersedes")
        inputs = loads(canonical({"lines": lines, "authorization": authorization}))
        snapshot = {
            "profile": PROFILE,
            "id": decision_id,
            "recorded_at": recorded_at,
            "supersedes": supersedes,
            **inputs,
            "plan": plan(inputs["lines"], authorization=inputs["authorization"]),
        }
        payload = canonical(snapshot)
        with self._write():
            prior = self._one("SELECT body FROM decisions WHERE id=?", decision_id)
            if prior:
                if prior[0] != payload:
                    raise Conflict("decision ID already has different evidence")
                return snapshot
            if supersedes is not None:
                old = self.replay(supersedes)
                old_ids = [(line["site"], line["id"]) for line in old["lines"]]
                new_ids = [(line["site"], line["id"]) for line in inputs["lines"]]
                if old_ids != new_ids or old["recorded_at"] >= recorded_at:
                    raise Conflict(
                        "correction needs the same demand and a later recording time"
                    )
                if self._one("SELECT id FROM decisions WHERE supersedes=?", supersedes):
                    raise Conflict("an existing correction superseded this decision")
            self._db.execute(
                "INSERT INTO decisions VALUES(?,?,?)",
                (decision_id, supersedes, payload),
            )
            grant = inputs["authorization"]
            if grant is not None and snapshot["plan"]["status"] == "planned":
                self._bind_grant(grant, decision_id)
        return snapshot

    def _bind_grant(self, grant, decision_id):
        """Bind accepted references once, in the same transaction as the decision."""
        key = grant["reference"]
        prior = self._one(
            "SELECT first_decision FROM consolidation_grants WHERE reference=?", key
        )
        if prior:
            frozen = self.replay(prior[0])["authorization"]
            if canonical(frozen) != canonical(grant):
                raise Conflict(
                    "consolidation reference already bound to different evidence"
                )
        else:
            self._db.execute(
                "INSERT INTO consolidation_grants VALUES(?,?)", (key, decision_id)
            )

    def replay(self, decision_id):
        """Read saved evidence and independently recompute it under its recorded profile."""
        row = self._one(
            "SELECT body,supersedes FROM decisions WHERE id=?",
            label(decision_id, "decision_id"),
        )
        if not row:
            raise Conflict("decision not found")
        saved = json.loads(row[0])
        if (
            saved["profile"] != PROFILE
            or saved["id"] != decision_id
            or saved["supersedes"] != row[1]
        ):
            raise Conflict("unsupported or inconsistent decision record")
        check = plan(saved["lines"], authorization=saved["authorization"])
        if canonical(check) != canonical(saved["plan"]):
            raise Conflict("saved decision cannot be reproduced")
        return saved

    @staticmethod
    def _group(saved, group_id):
        groups = saved["plan"].get("groups", [])
        for group in groups:
            if group["lines"][0] == group_id and group["result"]["order_packs"] > 0:
                return group
        raise Conflict("no positive, eligible group")

    def compare(self, decision_id, current_lines, *, authorization=None):
        """Explain a changed preview without replacing the original or linking an order."""
        saved = self.replay(decision_id)
        current = loads(
            canonical({"lines": current_lines, "authorization": authorization})
        )
        proposal = plan(current["lines"], authorization=current["authorization"])
        changes: list[dict] = []
        if canonical(current["lines"]) != canonical(saved["lines"]):
            changes = _changes(saved["lines"], current["lines"]) or [
                {"line": None, "fields": ["lines"]}
            ]
        if canonical(current["authorization"]) != canonical(saved["authorization"]):
            changes.append({"line": None, "fields": ["authorization"]})
        newer = self._one("SELECT id FROM decisions WHERE supersedes=?", decision_id)
        state = "current" if saved["plan"]["status"] == "planned" else "review"
        return {
            "status": "stale" if newer or changes else state,
            "superseded_by": newer[0] if newer else None,
            "changes": changes,
            "before": saved["plan"],
            "after": proposal,
        }

    def check_current(self, decision_id, current_lines, *, authorization=None):
        """Withdraw stale evidence. This check alone never grants release authority."""
        diff = self.compare(decision_id, current_lines, authorization=authorization)
        if diff["superseded_by"]:
            raise Conflict("superseded decision")
        if diff["status"] == "stale":
            fields = sorted(
                {key for change in diff["changes"] for key in change["fields"]}
            )
            raise Conflict("stale preview or authorization (" + ", ".join(fields) + ")")
        if diff["status"] == "review":
            raise Conflict("unresolved review finding")
        return diff["before"]

    def link_order(
        self, decision_id, group_id, ref, current_lines, *, authorization=None
    ):
        """Record the ERP's external order-line reference against one positive group.

        The group key is its first source ID. A retry of a known link returns the
        original group without applying a second effect, even after supersession.
        """
        label(group_id, "group_id")
        label(ref, "ref")
        with self._write():
            row = self._one("SELECT decision,group_id FROM orders WHERE ref=?", ref)
            saved = self.replay(decision_id)
            if row:
                if (
                    row != (decision_id, group_id)
                    or canonical(saved["lines"]) != canonical(current_lines)
                    or canonical(saved["authorization"]) != canonical(authorization)
                ):
                    raise Conflict(
                        "order reference already linked with different evidence"
                    )
                return self._group(saved, group_id)
            self.check_current(decision_id, current_lines, authorization=authorization)
            group = self._group(saved, group_id)
            try:
                self._db.execute(
                    "INSERT INTO orders VALUES(?,?,?)", (ref, decision_id, group_id)
                )
                self._db.executemany(
                    "INSERT INTO linked_demand VALUES(?,?,?)",
                    [
                        (source["site"], source["id"], ref)
                        for source in group["explanation"]["sources"]
                    ],
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("demand already linked to a purchase") from exc
            return group

    def order(self, ref):
        row = self._one(
            "SELECT decision,group_id FROM orders WHERE ref=?", label(ref, "ref")
        )
        if not row:
            raise Conflict("no recorded order reference")
        return self._group(self.replay(row[0]), row[1])

    def events(self, ref):
        return [
            json.loads(row[0])
            for row in self._db.execute(
                "SELECT body FROM events WHERE ref=? ORDER BY seq", (label(ref, "ref"),)
            )
        ]

    def balance(self, ref, *, as_of=None):
        return replay_stock(self.order(ref), self.events(ref), as_of=as_of)

    def append(self, ref, event):
        """Validate before recording. A lost reply can be recovered by event ID."""
        require(isinstance(event, dict), "expected a stock event")
        event_id = label(event.get("event_id"), "event_id")
        payload = canonical(event)
        frozen = loads(payload)
        with self._write():
            prior = self._one("SELECT ref,body FROM events WHERE id=?", event_id)
            if prior:
                if prior != (ref, payload):
                    raise Conflict("event ID already has different evidence")
                return self.balance(ref)
            group = self.order(ref)
            balance = replay_stock(group, [*self.events(ref), frozen])
            self._db.execute(
                "INSERT INTO events(id,ref,body) VALUES(?,?,?)",
                (event_id, ref, payload),
            )
            return balance
