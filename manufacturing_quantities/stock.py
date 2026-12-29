"""Pure evidence replay. Measured stock and planned purchases have separate lives."""

from datetime import datetime
from fractions import Fraction
import re

from .engine import conversion, validate_term
from .exact import count, fields, label, number, require, rows, fits
from .planning import canonical


def timestamp(value, path="at"):
    require(
        isinstance(value, str)
        and re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
        ),
        f"{path} must use UTC YYYY-MM-DDTHH:MM:SSZ",
    )
    try:
        datetime.fromisoformat(value)
    except ValueError:
        require(False, f"{path} must be a valid UTC instant")
    return value


def cut_dimension(quantity, unit, job_unit, mapping=None):
    """Translate a positive, exactly representable dimension. Layout stays with the solver."""
    value = number(quantity, positive=True)
    label(unit, "unit")
    label(job_unit, "job_unit")
    if job_unit not in ("MM", "IN"):
        return {"status": "review", "code": "unsupported_job_unit"}
    factor = conversion(unit, job_unit, mapping)
    if isinstance(factor, str):
        return {"status": "review", "code": factor}
    ticks = value * factor * 1000
    if ticks.denominator != 1 or ticks > 100_000_000:
        return {"status": "review", "code": "unrepresentable_dimension"}
    return {"status": "dimension", "ticks": int(ticks), "unit": job_unit.lower()}


def _stock_amount(amount, unit):
    require(amount >= 0, "stock amount cannot be negative")
    if unit == "EA":
        require(amount.denominator == 1, "posted pieces must be whole")
    return amount


def _receipt(event, agreement, pack):
    fields(event, "kind event_id at packs lot location held", "measured", "receipt")
    unit = agreement["stock_unit"]
    n = count(event["packs"], "receipt.packs")
    if agreement.get("basis", "fixed") == "nominal":
        measure = event.get("measured")
        fields(measure, "unit quantity", "conversion", "measured")
        source = label(measure["unit"], "measured.unit")
        factor = conversion(source, unit, measure.get("conversion"))
        require(isinstance(factor, Fraction), f"measurement: {factor}")
        actual = (
            number(measure["quantity"], "measured.quantity", positive=True) * factor
        )
    else:
        require(
            "measured" not in event, "fixed packs cannot substitute an actual weight"
        )
        actual = n * pack
    held = _stock_amount(number(event["held"], "held"), unit)
    require(held <= actual, "hold exceeds receipt")
    return {
        "receipt_id": event["event_id"],
        "lot": label(event["lot"], "lot"),
        "location": label(event["location"], "location"),
        "packs": n,
        "received": _stock_amount(actual, unit),
        "held": held,
        "usable": actual - held,
        "returned": Fraction(0),
    }


def _apply_change(event, receipts, unit):
    is_return = event["kind"] == "return"
    require(is_return or event["kind"] == "clear", "unsupported stock event")
    fields(
        event,
        "kind event_id at receipt_id quantity unit" + (" from" if is_return else ""),
        path=event["kind"],
    )
    receipt = receipts.get(label(event["receipt_id"], "receipt_id"))
    require(receipt is not None, "unknown original receipt")
    require(
        event["unit"] == unit, "clearance and returns must name the original stock unit"
    )
    quantity = _stock_amount(number(event["quantity"], positive=True), unit)
    origin = event["from"] if is_return else "held"
    require(origin in ("held", "usable"), "returns must identify held or usable stock")
    require(receipt[origin] >= quantity, f"insufficient {origin} stock on receipt")
    receipt[origin] -= quantity
    receipt["returned" if is_return else "usable"] += quantity


def replay_stock(group, events, *, as_of=None):
    """Replay a group from a trusted plan. The cutoff is inclusive.

    Equal timestamps follow insertion order. A retry of the same event is harmless.
    An event ID may never be used to replace previously accepted content.
    """
    if as_of is not None:
        timestamp(as_of, "as_of")
    agreement = group["explanation"]["agreement"]
    validate_term(agreement, "agreement")
    unit = agreement["stock_unit"]
    result = group["result"]
    ordered = count(result["order_packs"], "order_packs")
    pack = number(agreement["per_pack"], positive=True)
    require(
        result["status"] == "sized"
        and result["version"] == agreement["version"]
        and ordered % agreement["multiple"] == 0
        and ordered >= agreement.get("minimum_packs", 0)
        and result["received"] == str(ordered * pack),
        "inconsistent purchase evidence",
    )
    seen: dict[str, str] = {}
    receipts = {}
    last = ""
    physical_packs = 0
    for event in rows(events, "events"):
        require(isinstance(event, dict), "expected an event")
        key = label(event.get("event_id"), "event_id")
        at = timestamp(event.get("at"))
        if as_of is not None and at > as_of:
            continue
        body = canonical(event)
        if key in seen:
            require(seen[key] == body, "conflicting duplicate event")
            continue
        require(at >= last, "events must be chronological")
        last = at
        seen[key] = body
        if event.get("kind") == "receipt":
            receipt = _receipt(event, agreement, pack)
            physical_packs += receipt["packs"]
            require(
                physical_packs <= ordered, "over-receipt needs separate authorization"
            )
            receipts[key] = receipt
        else:
            require("kind" in event, "kind is required")
            _apply_change(event, receipts, unit)
    amounts = ["received", "held", "usable", "returned"]
    totals = dict.fromkeys(amounts, Fraction())
    for receipt in receipts.values():
        for key in amounts:
            totals[key] += receipt[key]
            require(fits(totals[key]), "stock total outside exact range")
    net = totals["received"] - totals["returned"]
    variance = totals["received"] - physical_packs * pack
    require(fits(net) and fits(variance), "stock balance outside exact range")
    require(net == totals["held"] + totals["usable"], "stock conservation failed")
    return {
        "unit": unit,
        "version": agreement["version"],
        "open_packs": ordered - physical_packs,
        "net": str(net),
        "variance": str(variance),
        **{k: str(v) for k, v in totals.items()},
        "receipts": [
            {**r, **{k: str(r[k]) for k in amounts}} for r in receipts.values()
        ],
    }
