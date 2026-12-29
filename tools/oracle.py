"""Generate independent answers with integer inequalities, not either calculator.

No product modules imported. Decimal rendering is constructed from integer
coefficients. Legal quantities are tried one by one, including the minimum.
"""

from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from itertools import product
from math import gcd
from random import Random

MAX = 2**53 - 1


def decimal(n, places):
    whole, tail = divmod(abs(n), 10**places)
    return ("-" if n < 0 else "") + f"{whole}.{tail:0{places}d}"


def ratio(n, d):
    common = gcd(n, d)
    return str(n // common) + (f"/{d // common}" if d != common else "")


def term(unit, pack, multiple, minimum=0):
    return {
        "part": "007",
        "supplier": "A",
        "stock_unit": unit,
        "version": "Feb",
        "effective": "2024-02-29",
        "expires": "2024-02-29",
        "per_pack": pack,
        "multiple": multiple,
        "minimum_packs": minimum,
    }


def order(qty, rule, source=None, factor=None):
    packet = {
        "operation": "order",
        "part": "007",
        "supplier": "A",
        "unit": source or rule["stock_unit"],
        "stock_unit": rule["stock_unit"],
        "as_of": "2024-02-29",
        "quantity": qty,
        "terms": [rule],
    }
    if factor:
        packet["conversion"] = dict(
            source=source,
            target=rule["stock_unit"],
            numerator=factor[0],
            denominator=factor[1],
            version="u3",
        )
    return packet


def expected(n, d, pack, divisor, multiple, minimum):
    # Exact demand n/d and increment pack/divisor. This is intentionally an
    # enumeration, independent of both implementations' ceiling formulae.
    whole = 0
    while whole * pack * d < n * divisor:
        whole += 1
    legal = 0
    previous = 0
    if n:
        for k in range(multiple, 1001, multiple):
            if k >= minimum:
                if k * pack * d >= n * divisor:
                    legal = k
                    break
                previous = k
        if not legal:
            raise AssertionError("generator limit")
    result = dict(
        status="sized",
        version="Feb",
        required=ratio(n, d),
        whole_packs=whole,
        order_packs=legal,
        received=ratio(legal * pack, divisor),
        overage=ratio(legal * pack * d - n * divisor, divisor * d),
    )
    breakdown = {
        "previous_legal": ratio(previous * pack, divisor),
        "overage": {
            "whole": ratio(whole * pack * d - n * divisor, divisor * d),
            "minimum": ratio(max(0, minimum - whole) * pack if n else 0, divisor),
            "multiple": ratio(
                (legal - max(whole, minimum)) * pack if n else 0, divisor
            ),
        },
    }
    return result, breakdown


def grid():
    mappings = [
        ("M", "M", 1, 1),
        ("MM", "M", 1, 1000),
        ("FT", "YD", 1, 3),
        ("IN", "MM", 127, 5),
        ("MM", "IN", 5, 127),
    ]
    for pack, (src, dst, mul, den), k, step, minimum, delta, scale in product(
        [100, 125, 700, 2500, 6000, 12000],
        mappings,
        range(1, 6),
        [1, 2, 3, 5],
        [0, 2, 7, 11],
        [-1, 0, 1],
        [3, 18],
    ):
        coefficient = k * den * pack * 10 ** (scale - 3) + delta
        rule = term(dst, decimal(pack, 3), step, minimum)
        packet = order(
            decimal(coefficient, scale), rule, src, (mul, den) if src != dst else None
        )
        # An earlier tie, a different supplier and an ineligible future rule.
        packet["terms"] = [
            dict(rule, effective="2024-01-01", version="old", per_pack="99"),
            dict(rule, supplier="B", per_pack="88"),
            rule,
            dict(rule, effective="2024-01-01", version="older", per_pack="77"),
            dict(
                rule,
                effective="2024-03-01",
                expires="2024-12-01",
                version="next",
                per_pack="66",
            ),
        ][:: (-1 if delta < 0 else 1)]
        result, evidence = expected(
            coefficient * mul, 10**scale * den, pack, 1000, step, minimum
        )
        yield (
            "grid",
            packet,
            result,
            {**evidence, "agreement": rule, "factor": ratio(mul, den)},
        )


def boundaries():
    for k, scale, delta in product(
        range(1, 11), (12, 14, 15, 16, 18, 20, 26, 27), [-1, 0, 1]
    ):
        n = 24 * k * 10**scale + delta
        result, evidence = expected(n, 10**scale, 12, 1, 2, 0)
        yield (
            "boundary",
            order(decimal(n, scale), term("EA", "12", 2)),
            result,
            evidence,
        )


def adjustments():
    with localcontext() as context:
        context.prec = 240
        for n, den in product(range(-2505, 2506, 5), (1, 3)):
            q = decimal(n, 3)
            packet = dict(
                operation="adjust",
                quantity=q,
                unit="FT",
                stock_unit="FT" if den == 1 else "YD",
            )
            if den != 1:
                packet["conversion"] = dict(
                    source="FT", target="YD", numerator=1, denominator=den
                )
            rounded = (Decimal(q) / den).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_EVEN
            )
            yield (
                "adjust",
                packet,
                dict(
                    status="adjusted",
                    exact=ratio(n, 1000 * den),
                    display=str(rounded) if rounded else "0.00",
                ),
                {},
            )


def reviews():
    for k in range(1, 101):
        p = order(str(k), term("M", "2.5", 3))
        one = p["terms"][0]
        for code, changes in [
            ("negative_demand", dict(quantity=f"-{k}", unit="NOT-A-UNIT", terms=[])),
            ("unknown_unit", dict(unit="UNKNOWN", stock_unit="UNKNOWN")),
            ("dimension_mismatch", dict(unit="EA", terms=[])),
            ("missing_conversion", dict(unit="MM", terms=[])),
            (
                "missing_conversion",
                dict(
                    unit="MM",
                    conversion=dict(
                        source="M", target="MM", numerator=1000, denominator=1
                    ),
                ),
            ),
            ("missing_terms", dict(supplier="B")),
            ("missing_terms", dict(as_of="2024-03-01")),
            (
                "ambiguous_terms",
                dict(terms=[one, dict(one, version="other", per_pack="1")]),
            ),
            ("quantity_out_of_range", dict(quantity=str(MAX * 10 + k))),
        ]:
            yield (
                "hold",
                {**p, **changes},
                dict(status="review", code=code),
                {"reason": code},
            )


def extremes():
    for q in ("0", str(MAX), "1" + "0" * 71, "0." + "0" * 59 + "1"):
        pack = "1" if q in ("0", str(MAX)) else q
        count = int(q) if pack == "1" else 1
        yield (
            "limits",
            order(q, term("EA" if pack == "1" else "M", pack, 1)),
            dict(
                status="sized",
                version="Feb",
                required=str(Decimal(q).as_integer_ratio()[0])
                if "." not in q
                else "1/" + str(10**60),
                whole_packs=count,
                order_packs=count,
                received=q if "." not in q else "1/" + str(10**60),
                overage="0",
            ),
            {},
        )
    for k in (0, 1, 2, 5):
        p = order("0", term("EA", "12", 3, k))
        result, evidence = expected(0, 1, 12, 1, 3, k)
        yield "limits", p, result, evidence


SEED = 20261229


def randomized():
    """Deterministic neighboring quantities with 3 through 60 decimal places."""
    rng = Random(SEED)
    for _ in range(2048):
        src, dst, mul, den = rng.choice(
            [
                ("FT", "YD", 1, 3),
                ("MM", "M", 1, 1000),
                ("MM", "IN", 5, 127),
                ("IN", "MM", 127, 5),
            ]
        )
        pack = rng.randint(10, 999999)
        step = rng.randint(1, 12)
        minimum = rng.randint(0, 80)
        k = rng.randint(1, 950 // mul)
        scale = rng.randint(3, 60)
        delta = rng.choice([-1, 0, 1]) * rng.randint(1, 9)
        coefficient = k * pack * den * 10 ** (scale - 3) + delta
        rule = term(dst, decimal(pack, 3), step, minimum)
        split = rng.choice([1, 2, 4])
        rule["increments_per_container"] = split
        packet = order(decimal(coefficient, scale), rule, src, (mul, den))
        result, proof = expected(
            coefficient * mul, 10**scale * den, pack, 1000, step, minimum
        )
        proof["containers"] = ratio(result["order_packs"], split)
        proof["factor"] = ratio(mul, den)
        proof["mapping_version"] = "u3"
        yield "randomized", packet, result, proof


def cases():
    yield from boundaries()
    yield from grid()
    yield from adjustments()
    yield from reviews()
    yield from extremes()
    yield from randomized()
