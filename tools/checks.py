"""Shared file runners for the independent conformance checks."""

import json
from pathlib import Path
import subprocess
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False)


def compare(actual, expected, context):
    if compact(actual) != compact(expected):
        raise AssertionError(f"{context}\n  got {actual}\n  expected {expected}")


def stream(command, dest, src=None):
    start = perf_counter()
    with dest.open("wb") as out:
        if src:
            with src.open("rb") as f:
                subprocess.run(command, cwd=ROOT, stdin=f, stdout=out, check=True)
        else:
            subprocess.run(command, cwd=ROOT, stdout=out, check=True)
    return round(perf_counter() - start, 3)


def probe(source, dest, *options):
    return stream(["node", "tools/probe.mjs", str(source), *options], dest)


def wire(source, dest):
    return stream(
        [
            "cargo",
            "run",
            "--offline",
            "--locked",
            "--quiet",
            "--manifest-path",
            "rust/Cargo.toml",
        ],
        dest,
        source,
    )
