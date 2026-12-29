"""Changed agreements, interrupted receipts and permission boundaries on real SQLite."""

from copy import deepcopy
from pathlib import Path
import json
from time import perf_counter
from contextlib import contextmanager

from .checks import compare, compact, probe
from manufacturing_quantities import History, Conflict, plan, InputError


@contextmanager
def blocked(reason, error=Conflict):
    try:
        yield
    except error:
        return
    raise AssertionError(reason + " escaped review")


def scenario(i):
    p = i + 6
    term = dict(
        version=f"old-{i}",
        part=f"P{i}",
        supplier="A",
        stock_unit="EA",
        effective="2026-01-01",
        per_pack=str(p),
        multiple=2,
    )
    packet = dict(
        operation="order",
        unit="EA",
        stock_unit="EA",
        quantity=str(p),
        part=term["part"],
        supplier="A",
        as_of="2026-06-01",
        terms=[term],
    )
    line = dict(
        site="P1",
        need_by="2026-06-12",
        demand_revision="BOM-1",
        supply_revision="stock-1",
        coverage={
            "builds": str(p),
            "per_build": "1",
            "yield": "1",
            "on_time": "0",
            "late": "0",
        },
        packet=packet,
    )
    original = [dict(deepcopy(line), id=f"{i}-{j}") for j in ("a", "b")]
    updated = deepcopy(original)
    for row in updated:
        row["packet"].update(as_of="2026-06-02")
        row["packet"]["terms"].append(
            dict(
                term,
                version=f"new-{i}",
                effective="2026-06-02",
                per_pack=str(p + 1),
                multiple=3,
            )
        )
    grant = dict(reference=f"approval-{i}", by="buyer-1", scope=deepcopy(original))
    return original, updated, grant


def timeline(i):
    def event(key, kind, time, **kwargs):
        return dict(
            event_id=f"{i}-{key}", kind=kind, at=f"2026-06-0{time}T08:00:00Z", **kwargs
        )

    first = event("r1", "receipt", 3, lot=f"L{i}", location="A", packs=1, held="2")
    second = event("r2", "receipt", 5, lot=f"M{i}", location="B", packs=1, held="0")
    on_hold = dict(unit="EA", quantity="1", receipt_id=first["event_id"])
    return [
        first,
        event("x1", "return", 4, **on_hold, **{"from": "held"}),
        event("c", "clear", 4, **on_hold),
        second,
        event(
            "x2",
            "return",
            6,
            unit="EA",
            quantity="1",
            receipt_id=second["event_id"],
            **{"from": "usable"},
        ),
    ]


def histories(tmp: Path, n=128):
    start = perf_counter()
    path = tmp / "decisions.db"
    source = tmp / "workflow.jsonl"
    answers = tmp / "reference.jsonl"
    ts_path = tmp / "workflow-ts.jsonl"
    before = "2026-06-01T08:00:00Z"
    later = "2026-06-02T08:00:00Z"
    checks = 0
    with (
        source.open("w", encoding="utf8") as inputs,
        answers.open("w", encoding="utf8") as expected,
    ):

        def send(row, answer):
            nonlocal checks
            print(compact(row), file=inputs)
            print(compact(answer), file=expected)
            checks += 1

        for i in range(n):
            p = i + 6
            original, updated, grant = scenario(i)
            again = dict(grant, reference=f"new-approval-{i}", scope=deepcopy(updated))
            key = original[0]["id"]
            decision = f"D{i}"
            correction = f"C{i}"
            ref = f"order-{i}/1"
            events = timeline(i)
            with History(path) as journal:
                apart = plan(original)
                compare(
                    [g["result"]["order_packs"] for g in apart["groups"]],
                    [2, 2],
                    "independent default",
                )
                send(dict(kind="plan", lines=original), apart)
                bad = plan(updated, authorization=grant)
                compare(
                    bad,
                    dict(status="review", code="authorization_mismatch"),
                    "stale authority",
                )
                send(dict(kind="plan", lines=updated, grant=grant), bad)
                saved = journal.record(
                    decision, original, recorded_at=before, authorization=grant
                )
                send(dict(kind="plan", lines=original, grant=grant), saved["plan"])
                with blocked("revoked authorization"):
                    journal.link_order(decision, key, ref, original)
                with blocked("stale agreement"):
                    journal.link_order(decision, key, ref, updated, authorization=grant)
                group = journal.link_order(
                    decision, key, ref, original, authorization=grant
                )
                compare(
                    group["result"],
                    dict(
                        status="sized",
                        version=f"old-{i}",
                        required=str(p * 2),
                        whole_packs=2,
                        order_packs=2,
                        received=str(p * 2),
                        overage="0",
                    ),
                    "authorized decision",
                )
                change = journal.record(
                    correction,
                    updated,
                    recorded_at=later,
                    authorization=again,
                    supersedes=decision,
                )
                send(dict(kind="plan", lines=updated, grant=again), change["plan"])
                compare(
                    change["plan"]["groups"][0]["result"],
                    dict(
                        status="sized",
                        version=f"new-{i}",
                        required=str(p * 2),
                        whole_packs=2,
                        order_packs=3,
                        received=str(3 * (p + 1)),
                        overage=str(p + 3),
                    ),
                    "revised terms",
                )
                with blocked("superseded preview"):
                    journal.check_current(decision, original, authorization=grant)
                with blocked("repeat purchase with revised terms"):
                    journal.link_order(
                        correction, key, ref + "-new", updated, authorization=again
                    )
                journal.append(
                    ref, events[0]
                )  # Simulate the caller losing the response.
            with History(path) as reopened:
                compare(reopened.replay(decision), saved, "frozen old decision")
                compare(reopened.replay(correction), change, "revised decision")
                compare(
                    reopened.link_order(
                        decision, key, ref, original, authorization=grant
                    ),
                    group,
                    "link retry",
                )
                first = reopened.append(ref, events[0])
                compare(
                    [first[k] for k in ("held", "usable", "open_packs")],
                    ["2", str(p - 2), 1],
                    "partial",
                )
                with blocked("rewritten receipt"):
                    reopened.append(ref, dict(events[0], held="1"))
                for event in events[1:]:
                    reopened.append(ref, event)
                with blocked("over-return", InputError):
                    reopened.append(
                        ref, dict(events[-1], event_id=f"excess-{i}", quantity=str(p))
                    )
            with History(path) as audit:
                final = audit.balance(ref)
                compare(audit.events(ref), events, "stable event count")
                compare(
                    audit.balance(ref, as_of=events[0]["at"]),
                    first,
                    "historical cutoff",
                )
                compare(
                    [
                        final[k]
                        for k in (
                            "unit",
                            "version",
                            "open_packs",
                            "received",
                            "held",
                            "returned",
                            "usable",
                            "net",
                            "variance",
                        )
                    ],
                    [
                        "EA",
                        f"old-{i}",
                        0,
                        str(p * 2),
                        "0",
                        "2",
                        str(p * 2 - 2),
                        str(p * 2 - 2),
                        "0",
                    ],
                    "old agreement controls stock",
                )
                compare(
                    [row["usable"] for row in final["receipts"]],
                    [str(p - 1)] * 2,
                    "per receipt conservation",
                )
                send(
                    dict(
                        kind="stock", group=group, events=events, cutoff=events[0]["at"]
                    ),
                    first,
                )
                send(
                    dict(kind="stock", group=group, events=events + [events[0]]), final
                )
    seconds = probe(source, ts_path)
    with ts_path.open("rb") as actual, answers.open("rb") as truth:
        for j, (a, b) in enumerate(zip(actual, truth, strict=True), 1):
            compare(json.loads(a), json.loads(b), f"workflow row {j}")
    return dict(
        changed=n,
        reopened=n,
        old_decisions_reproduced=n,
        stale_or_revoked_blocked=3 * n,
        duplicate_purchases_blocked=n,
        duplicate_receipts_recovered=n,
        stock_events=5 * n,
        typescript_matches=checks,
        seconds=round(perf_counter() - start, 3),
        node_pass_seconds=seconds,
    )
