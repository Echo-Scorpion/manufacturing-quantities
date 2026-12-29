"""One decision at a time. Separate terms, conversion and commercial rounding."""

from fractions import Fraction
from math import ceil

from .exact import (
    MAX_COUNT,
    FAMILIES,
    count,
    day,
    display,
    fields,
    fits,
    label,
    number,
    require,
    rows,
)


def review(code):
    return {
        "result": {"status": "review", "code": code},
        "explanation": {"reason": code},
    }


def conversion(unit, target, mapping):
    """Return an exact physical factor or an explicit business finding."""
    if mapping is not None:
        fields(mapping, "source target numerator denominator", "version", "conversion")
        for name in ("source", "target"):
            label(mapping[name], f"conversion.{name}")
        if "version" in mapping:
            label(mapping["version"], "conversion.version")
        for name in ("numerator", "denominator"):
            count(mapping[name], f"conversion.{name}")
    if unit not in FAMILIES or target not in FAMILIES:
        return "unknown_unit"
    if FAMILIES[unit] != FAMILIES[target]:
        return "dimension_mismatch"
    if unit == target:
        return Fraction(1)
    if mapping is None or (mapping["source"], mapping["target"]) != (unit, target):
        return "missing_conversion"
    return Fraction(mapping["numerator"], mapping["denominator"])


def validate_term(term, path):
    fields(
        term,
        "part supplier stock_unit effective version per_pack multiple",
        "minimum_packs expires basis increments_per_container",
        path,
    )
    for key in ("part", "supplier", "stock_unit", "version"):
        label(term[key], f"{path}.{key}")
    start = day(term["effective"], f"{path}.effective")
    if "expires" in term:
        require(
            day(term["expires"], f"{path}.expires") >= start,
            f"{path}.expires precedes effective",
        )
    number(term["per_pack"], f"{path}.per_pack", positive=True)
    count(term["multiple"], f"{path}.multiple")
    count(term.get("minimum_packs", 0), f"{path}.minimum_packs", 0)
    count(term.get("increments_per_container", 1), f"{path}.increments_per_container")
    basis = term.get("basis", "fixed")
    require(
        basis == "fixed"
        or (basis == "nominal" and FAMILIES.get(term["stock_unit"]) == "mass"),
        f"{path}.basis must be fixed or nominal mass",
    )


def scope(obj):
    return obj["part"], obj["supplier"], obj["stock_unit"]


def select(packet):
    eligible = [
        r
        for r in packet["terms"]
        if scope(r) == scope(packet)
        and r["effective"] <= packet["as_of"] <= r.get("expires", "9999-12-31")
    ]
    if not eligible:
        return "missing_terms"
    latest = max(r["effective"] for r in eligible)
    winners = [r for r in eligible if r["effective"] == latest]
    if len(winners) != 1:
        return "ambiguous_terms"
    return winners[0]


def size(required, term, trace):
    """The previous admissible purchase proves minimality even with a minimum."""
    pack = number(term["per_pack"], "per_pack", positive=True)
    minimum = term.get("minimum_packs", 0)
    multiple = term["multiple"]
    whole = ceil(required / pack)
    base = max(whole, minimum) if required else 0
    ordered = base + (-base % multiple)
    if ordered > MAX_COUNT:
        return review("quantity_out_of_range")
    previous = ordered - multiple
    receipt = pack * ordered
    if not fits(receipt - required) or not fits(whole * pack - required):
        return review("quantity_out_of_range")
    result = {
        "status": "sized",
        "version": term["version"],
        "required": str(required),
        "whole_packs": whole,
        "order_packs": ordered,
        "received": str(receipt),
        "overage": str(receipt - required),
    }
    explanation = {
        **trace,
        "agreement": dict(term),
        "planned_basis": term.get("basis", "fixed"),
        "containers": str(Fraction(ordered, term.get("increments_per_container", 1))),
        "previous_legal": str(previous * pack if previous >= minimum else 0),
        "overage": {
            "whole": str(whole * pack - required),
            "minimum": str((base - whole) * pack),
            "multiple": str((ordered - base) * pack),
        },
    }
    return {"result": result, "explanation": explanation}


def inspect(packet):
    fields(
        packet,
        "operation quantity unit stock_unit",
        "conversion part supplier as_of terms",
    )
    op = packet["operation"]
    require(op in ("order", "adjust"), "operation must be order or adjust")
    qty = number(packet["quantity"])
    unit = label(packet["unit"], "unit")
    target = label(packet["stock_unit"], "stock_unit")
    mapping = packet.get("conversion")
    factor = conversion(unit, target, mapping)
    if op == "order":
        fields(
            packet,
            "operation quantity unit stock_unit part supplier as_of terms",
            "conversion",
        )
        for key in ("part", "supplier"):
            label(packet[key], key)
        day(packet["as_of"], "as_of")
        seen = set()
        for index, term in enumerate(rows(packet["terms"], "terms")):
            validate_term(term, f"terms[{index}]")
            identity = (*scope(term), term["version"])
            require(identity not in seen, "duplicate version in agreement scope")
            seen.add(identity)
        if qty < 0:
            return "negative_demand"
    else:
        fields(packet, "operation quantity unit stock_unit", "conversion")
    if isinstance(factor, str):
        return factor
    trace = {
        "source": unit,
        "target": target,
        "quantity": packet["quantity"],
        "factor": str(factor),
        "mapping_version": (mapping or {}).get("version") if unit != target else None,
    }
    return qty * factor, trace


def preview(packet):
    """Return the stable response and a separate explanation without mutating input."""
    checked = inspect(packet)
    if isinstance(checked, str):
        return review(checked)
    required, trace = checked
    if packet["operation"] == "adjust":
        return {
            "result": {
                "status": "adjusted",
                "exact": str(required),
                "display": display(required),
            },
            "explanation": trace,
        }
    term = select(packet)
    if isinstance(term, str):
        return review(term)
    return size(required, term, trace)


def calculate(packet):
    return preview(packet)["result"]
