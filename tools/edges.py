"""Cross-runtime refusal checks outside the valid, modeled fixture domain."""

from copy import deepcopy
import json
from manufacturing_quantities import InputError, preview, cut_dimension, plan
from manufacturing_quantities.exact import loads
from .checks import compact, compare, probe, ROOT
from .workflow import scenario


def malformed():
    source = ROOT / "examples/01-pairs-of-boxes/input.json"
    p = loads(source.read_text("utf8"))
    for q in [
        25,
        True,
        None,
        {},
        ["25"],
        "",
        "0.",
        "-.25",
        " 1",
        "+2",
        "1e2",
        "NaN",
        "1/3",
        "٢",
        "1\n",
        "1" * 73,
        "0." + "2" * 61,
    ]:
        yield compact(dict(p, quantity=q))
    for key, value in [
        ("operation", "ship"),
        ("terms", None),
        ("as_of", "2025-02-29"),
        ("as_of", "0000-01-01"),
        ("unit", "A\x00"),
        ("supplier", "A "),
        ("part", "\ud800"),
        ("part", ""),
        ("part", "A" * 129),
        ("terms", p["terms"] * 2),
        ("authorization", True),
    ]:
        yield compact({**p, key: value})
    for key, value in [
        ("multiple", 0),
        ("multiple", True),
        ("multiple", 2**53),
        ("minimum_packs", -1),
        ("per_pack", "0"),
        ("per_pack", "-1"),
        ("per_pack", 1),
        ("expires", "2024-01-01"),
        ("increments_per_container", 0),
        ("basis", "nominal"),
        ("discount", "auto"),
    ]:
        new = deepcopy(p)
        new["terms"][0][key] = value
        yield compact(new)
    for val in [0, -1, "1", 2**53]:
        yield compact(
            dict(
                p,
                conversion=dict(source="M", target="MM", numerator=1, denominator=val),
            )
        )
    base = compact(p)
    yield base.replace('"unit":', '"unit":"EA","unit":')
    yield base.replace('"unit":', '"un\\u0069t":"EA","unit":')
    yield base.replace('"multiple":2', '"multiple":1,"multiple":2')
    yield base.replace('"multiple":2', '"multiple":2e0')
    yield base.replace('"multiple":2', '"multiple":2.0')
    yield base.replace('"multiple":2', '"multiple":2.0000000000000000001')
    yield base + base
    yield base[:-1]
    yield "null"
    yield '{"operation":"order","quantity":"10"}'


def malformed_plans():
    """Malformed evidence must not survive as a seemingly valid business hold."""
    original, updated, grant = scenario(6)
    for field, bad in [("multiple", 0), ("per_pack", "-1")]:
        invalid = deepcopy(original)
        invalid[1]["packet"]["terms"][0][field] = bad
        yield dict(kind="invalid_plan", lines=deepcopy(invalid), grant=grant)
        invalid[0]["packet"]["quantity"] = "-1"
        yield dict(kind="invalid_plan", lines=invalid)
    missing = deepcopy(original)
    missing[0]["packet"]["terms"] = []
    missing[0]["coverage"] = False
    yield dict(kind="invalid_plan", lines=missing)
    invalid_grant = deepcopy(grant)
    invalid_grant["scope"][0]["coverage"]["yield"] = "0"
    yield dict(kind="invalid_plan", lines=updated, grant=invalid_grant)


def edges(tmp):
    rows = []
    for text in malformed():
        try:
            preview(loads(text))
        except InputError:
            rows.append((dict(kind="invalid", text=text), dict(status="invalid")))
        else:
            raise AssertionError(f"Python accepted {text[:300]}")
    count = len(rows)
    for request in malformed_plans():
        try:
            plan(request["lines"], authorization=request.get("grant"))
        except InputError:
            rows.append((request, dict(status="invalid")))
        else:
            raise AssertionError(f"Python accepted malformed plan {request}")
    invalid_plans = len(rows) - count
    for args, want in [
        (["1", "M", "MM"], dict(status="review", code="missing_conversion")),
        (
            [
                "1",
                "M",
                "MM",
                dict(source="M", target="MM", numerator=1000, denominator=1),
            ],
            dict(status="dimension", unit="mm", ticks=1000000),
        ),
        (
            [
                "1",
                "IN",
                "MM",
                dict(source="IN", target="MM", numerator=127, denominator=5),
            ],
            dict(status="dimension", unit="mm", ticks=25400),
        ),
        (["0.001", "IN", "IN"], dict(status="dimension", unit="in", ticks=1)),
        (["100000", "MM", "MM"], dict(status="dimension", unit="mm", ticks=100000000)),
        (
            ["100000.001", "MM", "MM"],
            dict(status="review", code="unrepresentable_dimension"),
        ),
        (
            ["1.0001", "MM", "MM"],
            dict(status="review", code="unrepresentable_dimension"),
        ),
        (["1", "EA", "MM"], dict(status="review", code="dimension_mismatch")),
        (["1", "YD", "M"], dict(status="review", code="unsupported_job_unit")),
    ]:
        compare(cut_dimension(*args), want, "cut dimension")
        rows.append((dict(kind="cut", args=args), want))
    data = tmp / "invalid-and-dimensions.jsonl"
    out = tmp / "node-edges.jsonl"
    data.write_text("".join(compact(row) + "\n" for row, _ in rows), encoding="utf8")
    probe(data, out)
    with out.open("rb") as answers:
        for row, (original, want) in zip(answers, rows, strict=True):
            compare(json.loads(row), want, compact(original))
    return dict(
        malformed_rejected=count,
        malformed_plans_rejected=invalid_plans,
        dimensions=len(rows) - count - invalid_plans,
    )
