"""CLI process startup and warm per-call time. No human or review time."""

import json
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

from manufacturing_quantities import calculate
from .checks import ROOT, compare, compact

REPEATS = 40
SAMPLES = 7


def cli():
    folder = ROOT / "examples/11-just-over-a-pack"
    answer = json.loads((ROOT / "expected/11-just-over-a-pack.json").read_text("utf8"))
    commands = [
        ("python", [sys.executable, "-B", "app.py"]),
        ("node", ["node", "cli.mjs"]),
    ]
    elapsed = {name: [] for name, _ in commands}
    for i in range(6):
        for name, program in commands[:: (-1 if i % 2 else 1)]:
            start = perf_counter_ns()
            raw = subprocess.check_output([*program, folder], cwd=ROOT, timeout=90)
            ms = (perf_counter_ns() - start) / 1_000_000
            compare(json.loads(raw), answer, "new process " + name)
            if i:
                elapsed[name].append(round(ms, 3))
    return elapsed


def in_process():
    expected = sorted((ROOT / "expected").glob("*.json"))
    inputs = [
        json.loads((ROOT / "examples" / p.stem / "input.json").read_text("utf8"))
        for p in expected
    ]
    answers = [json.loads(p.read_text("utf8")) for p in expected]
    times = []
    for sample in range(SAMPLES + 1):
        start = perf_counter_ns()
        for _ in range(REPEATS):
            results = [calculate(row) for row in inputs]
        us = (perf_counter_ns() - start) / (len(inputs) * REPEATS * 1000)
        compare(results, answers, "Python warm pass")
        if sample:
            times.append(round(us, 3))
    payload = compact(
        dict(inputs=inputs, answers=answers, repeats=REPEATS, samples=SAMPLES)
    )
    node = json.loads(
        subprocess.check_output(
            ["node", "tools/latency.mjs"], cwd=ROOT, input=payload.encode(), timeout=90
        )
    )
    return len(inputs) * REPEATS, {"python": times, **node}


def main():
    fresh = cli()
    calls, steady = in_process()
    report = {
        "python": platform.python_version(),
        "node": subprocess.check_output(["node", "-v"], text=True).strip(),
        "platform": platform.system(),
        "fresh_process_ms": fresh,
        "batch_calls": calls,
        "warm_us_per_call": steady,
    }
    for field in ("fresh_process_ms", "warm_us_per_call"):
        report["median_" + field] = {
            key: round(median(value), 3) for key, value in report[field].items()
        }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
