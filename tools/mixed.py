"""Independent mixed-unit demand check. All reference math uses integer inch ticks."""

from copy import deepcopy
from hashlib import sha256
import json
from math import gcd

from manufacturing_quantities import History, plan
from .checks import compare, compact, probe, wire
from .workflow import blocked

SCALE = 10**18
YARD = 36 * SCALE
PACK = 18 * SCALE


def yards(ticks):
    d = gcd(ticks, YARD)
    return str(ticks // d) if d == YARD else f"{ticks // d}/{YARD // d}"


def expected(ticks, minimum):
    whole = next(n for n in range(21) if n * PACK >= ticks)
    legal = [0] + [n for n in range(2, 21, 2) if n >= minimum]
    i = next(i for i, n in enumerate(legal) if n * PACK >= ticks)
    bought = legal[i]
    return {
        "status": "sized",
        "version": "half-yard",
        "whole_packs": whole,
        "order_packs": bought,
        "required": yards(ticks),
        "received": yards(bought * PACK),
        "overage": yards(bought * PACK - ticks),
    }, yards(legal[i - 1] * PACK)


def line(unit, quantity, denominator, minimum):
    scope = dict(part="strip", supplier="A", stock_unit="YD")
    term = dict(
        **scope,
        version="half-yard",
        effective="2026-06-01",
        per_pack="0.5",
        multiple=2,
        minimum_packs=minimum,
    )
    mapping = dict(
        source=unit,
        target="YD",
        numerator=1,
        denominator=denominator,
        version="map-" + unit,
    )
    packet = dict(
        **scope,
        operation="order",
        unit=unit,
        quantity=quantity,
        conversion=mapping,
        terms=[term],
        as_of="2026-06-02",
    )
    return dict(
        id="cut-" + unit,
        site="Store",
        need_by="2026-06-08",
        demand_revision="BOM-" + unit,
        supply_revision="Freeze-42",
        packet=packet,
    )


def grant(lines):
    return dict(by="buyer", reference="approved", scope=deepcopy(lines))


def inches(ticks):
    units, fraction = divmod(ticks, SCALE)
    return f"{units}.{fraction:018}"


def scenarios():
    for k in range(1, 9):
        for offset in (-1, 0, 1):
            for minimum in (0, 3):
                second = k * YARD - 12 * SCALE + offset
                lines = [
                    line("FT", "1", 3, minimum),
                    line("IN", inches(second), 36, minimum),
                ]
                yield lines, second, minimum


def variants(lines, second, minimum):
    first = 12 * SCALE
    approval = grant(lines)
    yield lines, None, [expected(first, minimum), expected(second, minimum)]
    yield lines, approval, [expected(first + second, minimum)]
    yield lines[::-1], approval, "authorization_mismatch"
    for field in ("revision", "site", "terms", "conversion", "quantity"):
        changed = deepcopy(lines)
        row = changed[1]
        packet = row["packet"]
        if field == "revision":
            row["demand_revision"] = "Later"
        elif field == "site":
            row["site"] = "Elsewhere"
        elif field == "terms":
            packet["terms"][0]["minimum_packs"] += 1
        elif field == "conversion":
            packet.pop("conversion")
        else:
            packet["quantity"] = inches(second + 1)
        yield changed, approval, "authorization_mismatch"
        if field in ("site", "terms"):
            yield changed, grant(changed), "incompatible_demand"
        if field == "conversion":
            yield changed, grant(changed), "missing_conversion"


def check(view, want):
    if isinstance(want, str):
        finding = dict(status="review", code=want)
        if want == "missing_conversion":
            finding["line"] = "cut-IN"
        compare(view, finding, "mixed-unit hold")
        return
    groups = view["groups"]
    combined = len(want) == 1
    compare(view["status"], "planned", "planning status")
    compare(
        view["authorization"],
        {"reference": "approved", "by": "buyer"} if combined else None,
        "explicit permission",
    )
    compare(
        [g["lines"] for g in groups],
        [["cut-FT", "cut-IN"]] if combined else [["cut-FT"], ["cut-IN"]],
        "group membership",
    )
    sources = [s for g in groups for s in g["explanation"]["sources"]]
    compare(
        [[s["id"], s["mapping_version"], s["factor"]] for s in sources],
        [["cut-FT", "map-FT", "1/3"], ["cut-IN", "map-IN", "1/36"]],
        "conversion sources",
    )
    for group, (answer, previous) in zip(groups, want, strict=True):
        compare(group["result"], answer, "integer inch coverage")
        compare(group["explanation"]["previous_legal"], previous, "smaller purchase")


def changed_mapping(path, lines):
    """Numerically equivalent mappings still need fresh approval and provenance."""
    original = grant(lines)
    with History(path) as log:
        saved = log.record(
            "D1", lines, recorded_at="2026-06-02T10:00:00Z", authorization=original
        )
        revised = deepcopy(lines)
        revised[1]["packet"]["conversion"].update(
            version="map-IN-v2", numerator=2, denominator=72
        )
        stale = log.compare("D1", revised, authorization=original)
        compare(stale["status"], "stale", "changed conversion")
        compare(stale["after"]["code"], "authorization_mismatch", "stale grant")
        with blocked("numerically equivalent replacement mapping"):
            log.link_order("D1", "cut-FT", "PO-1", revised, authorization=original)
        corrected = log.record(
            "D2",
            revised,
            recorded_at="2026-06-03T10:00:00Z",
            authorization=dict(grant(revised), reference="approved-again"),
            supersedes="D1",
        )
    with History(path) as log:
        compare(log.replay("D1"), saved, "old mapping replay")
        compare(log.replay("D2"), corrected, "new mapping replay")
        old = saved["plan"]["groups"][0]
        new = corrected["plan"]["groups"][0]
        compare(new["result"], old["result"], "equivalent factors")
        compare(
            new["explanation"]["sources"][1]["mapping_version"],
            "map-IN-v2",
            "new mapping",
        )


def mixed(tmp):
    pairs = list(scenarios())
    cases = [row for case in pairs for row in variants(*case)]
    inputs, output = tmp / "mixed.jsonl", tmp / "mixed-ts.jsonl"
    stream = "".join(
        compact(dict(kind="plan", lines=lines, grant=authorization)) + "\n"
        for lines, authorization, _ in cases
    ).encode()
    inputs.write_bytes(stream)
    probe(inputs, output)
    groups = []
    for (lines, authorization, want), row in zip(
        cases, output.read_bytes().splitlines(), strict=True
    ):
        py = plan(lines, authorization=authorization)
        ts = json.loads(row)
        check(py, want)
        check(ts, want)
        compare(ts, py, "full mixed-unit plan")
        groups.extend(g["result"] for g in py.get("groups", []))
    decisions = tmp / "mixed-decisions.jsonl"
    decisions.write_bytes("".join(compact(g) + "\n" for g in groups).encode())
    for consumer in ("typescript", "rust"):
        answers = tmp / f"mixed-{consumer}-read.jsonl"
        if consumer == "rust":
            wire(decisions, answers)
        else:
            probe(decisions, answers, "--display")
        compare(
            [json.loads(r) for r in answers.read_bytes().splitlines()], groups, consumer
        )
    for i, (lines, _, _) in enumerate(pairs):
        changed_mapping(tmp / f"mapping-{i}.db", lines)
    holds = sum(isinstance(case[2], str) for case in cases)
    compare(
        [len(pairs), len(cases), holds, len(groups)],
        [48, 528, 432, 144],
        "mixed workload",
    )
    return dict(
        inputs_sha256=sha256(stream).hexdigest(),
        demand_pairs=len(pairs),
        checked_per_calculator=len(cases),
        holds_per_calculator=holds,
        decisions_per_reader=len(groups),
        mapping_histories_replayed=len(pairs),
        stale_mapping_links_blocked=len(pairs),
    )
