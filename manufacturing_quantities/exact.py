"""Shared wire validation. No binary floats, inferred units or display arithmetic."""

from datetime import date
from fractions import Fraction
import json
import re

MAX_COUNT = 2**53 - 1
MAX_ROWS = 1000
MAX_BYTES = 1_048_576
COMPONENT_LIMIT = 10**512
FAMILIES = {
    "EA": "count",
    "MM": "length",
    "M": "length",
    "IN": "length",
    "FT": "length",
    "YD": "length",
    "G": "mass",
    "KG": "mass",
}


class InputError(ValueError):
    """The caller must repair the packet before it can be evaluated."""


def require(condition, message):
    if not condition:
        raise InputError(message)


def fields(obj, required, optional="", path="packet"):
    require(type(obj) is dict, f"{path} must be an object")
    needed = set(required.split())
    for key in sorted(needed):
        require(key in obj, f"{path}.{key} is required")
    for key in obj:
        require(
            key in needed or key in optional.split(), f"{path}.{key} is unsupported"
        )


def label(s, path):
    require(
        isinstance(s, str)
        and 1 <= len(s) <= 128
        and not re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", s)
        and s == s.strip(" "),
        f"{path} must be a nonempty identifier without outer spaces or controls",
    )
    return s


def day(s, path):
    require(
        isinstance(s, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s),
        f"{path} must use YYYY-MM-DD",
    )
    try:
        date.fromisoformat(s)
    except ValueError as exc:
        raise InputError(f"{path} must be a calendar date") from exc
    return s


def number(s, path="quantity", *, positive=False):
    require(
        isinstance(s, str)
        and len(s) <= 74
        and re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,60})?", s)
        and len(s.lstrip("-").replace(".", "")) <= 72,
        f"{path} must be a decimal string (72 digits, up to 60 fractional)",
    )
    value = Fraction(s)
    require(not positive or value > 0, f"{path} must be positive")
    return value


def count(v, path, minimum=1):
    require(
        type(v) is int and minimum <= v <= MAX_COUNT,
        f"{path} must be an integer from {minimum} to {MAX_COUNT}",
    )
    return v


def rows(xs, path, minimum=0):
    require(
        isinstance(xs, list) and minimum <= len(xs) <= MAX_ROWS,
        f"{path} must contain {minimum}..{MAX_ROWS} rows",
    )
    return xs


def display(q):
    cents = round(q * 100)  # Fraction.__round__ uses ties to even.
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def fits(q):
    """Every intermediate aggregate must fit the common exact wire profile."""
    return abs(q.numerator) < COMPONENT_LIMIT and q.denominator < COMPONENT_LIMIT


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate key {key}")
        obj[key] = value
    return obj


def _invalid(token):
    raise InputError(f"unsupported JSON number {token[:20]}")


def _integer(token):
    require(len(token.removeprefix("-")) <= 16, "unsafe integer metadata")
    value = int(token)
    require(abs(value) <= MAX_COUNT, "unsafe integer metadata")
    return value


def loads(payload):
    """Decode JSON text without losing integer precision or repeated keys."""
    require(isinstance(payload, str), "expected JSON text")
    try:
        require(len(payload.encode("utf8")) <= MAX_BYTES, "packet exceeds 1 MiB")
        return json.loads(
            payload,
            object_pairs_hook=_unique,
            parse_int=_integer,
            parse_constant=_invalid,
            parse_float=_invalid,
        )
    except (ValueError, RecursionError) as exc:
        raise InputError(str(exc)) from exc
