"""Demand checks at the ERP boundary. Neither allocates stock nor posts orders."""

from fractions import Fraction
import json

from .exact import fields, rows, number, require, label, day, fits
from .engine import inspect, select, size

LINE = "id site need_by demand_revision supply_revision packet"


def canonical(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def _gross(coverage):
    fields(coverage, "builds per_build yield on_time late", path="coverage")
    builds, per_build, on_time, late = (
        number(coverage[k], "coverage." + k)
        for k in ("builds", "per_build", "on_time", "late")
    )
    factor = number(coverage["yield"], "coverage.yield", positive=True)
    require(
        factor <= 1 and min(builds, per_build, on_time, late) >= 0,
        "coverage needs nonnegative quantities and yield in (0, 1]",
    )
    return builds * per_build / factor, on_time + late


def _check_line(line, checked, coverage):
    packet = line["packet"]
    if isinstance(checked, str):
        return checked
    required, trace = checked
    agreement = select(packet)
    if isinstance(agreement, str):
        return agreement
    source = {key: line[key] for key in LINE.split() if key != "packet"}
    source.update(trace, required=str(required))
    if coverage is not None:
        gross, sourced = coverage
        if gross != sourced + number(packet["quantity"]):
            return "coverage_mismatch"
        source.update(gross=str(gross), coverage=dict(line["coverage"]))
    key = (
        line["site"],
        line["need_by"],
        line["supply_revision"],
        packet["as_of"],
        agreement,
    )
    return key, required, source


def _inspect_lines(lines):
    """Validate the complete input before acting on any business finding."""
    ids = set()
    inspected = []
    for i, line in enumerate(rows(lines, "lines", 1)):
        fields(line, LINE, "coverage", f"lines[{i}]")
        for k in ("id", "site", "demand_revision", "supply_revision"):
            label(line[k], f"lines[{i}].{k}")
        day(line["need_by"], "need_by")
        require(line["id"] not in ids, "duplicate line id")
        ids.add(line["id"])
        packet = line["packet"]
        checked = inspect(packet)
        require(packet["operation"] == "order", "demand lines must contain orders")
        coverage = _gross(line["coverage"]) if "coverage" in line else None
        inspected.append((line, checked, coverage))
    return inspected


def plan(lines, *, authorization=None):
    """Size separate lines by default. Only the trusted caller supplies approval evidence.

    A grant covers the full ordered set. It is never inferred from matching items.
    The caller is responsible for checking identity, entitlements and revocation.
    """
    inspected = _inspect_lines(lines)
    grant = None
    if authorization is not None:
        fields(authorization, "reference by scope", path="authorization")
        grant = {
            k: label(authorization[k], "authorization." + k)
            for k in ("reference", "by")
        }
        if len(lines) < 2 or canonical(authorization["scope"]) != canonical(lines):
            # A stale grant may be retained as a review only if it is well formed.
            _inspect_lines(authorization["scope"])
            return {"status": "review", "code": "authorization_mismatch"}
    ready = []
    for line, checked, coverage in inspected:
        item = _check_line(line, checked, coverage)
        if isinstance(item, str):
            return {"status": "review", "code": item, "line": line["id"]}
        ready.append(item)
    if grant and any(item[0] != ready[0][0] for item in ready):
        return {"status": "review", "code": "incompatible_demand"}
    groups = []
    for pool in [ready] if grant else ([item] for item in ready):
        units = Fraction()
        for item in pool:
            units += item[1]
            if not fits(units):
                return {"status": "review", "code": "quantity_out_of_range"}
        sources = [item[2] for item in pool]
        agreement = pool[0][0][-1]
        view = size(units, agreement, {"sources": sources, "as_of": pool[0][0][3]})
        if view["result"]["status"] == "review":
            return view["result"]
        if agreement["stock_unit"] == "EA" and "/" in view["result"]["received"]:
            return {"status": "review", "code": "fractional_piece_receipt"}
        groups.append({"lines": [s["id"] for s in sources], **view})
    return {"status": "planned", "authorization": grant, "groups": groups}
