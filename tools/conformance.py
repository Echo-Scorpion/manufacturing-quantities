"""Run with python -m tools.conformance after npm run build. No external services."""

from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from manufacturing_quantities import preview, calculate
from manufacturing_quantities.exact import loads
from . import oracle

from .checks import ROOT, compact, compare, probe, wire
from .workflow import histories
from .edges import edges
from .mixed import mixed


def control():
    # Deliberately unsafe comparator: fill in an absent same-dimension mapping,
    # and take a first matching term even when another ties it.
    escaped = []
    for n in range(6, 11):
        source = next((ROOT / "examples").glob(f"{n:02}-*/input.json"))
        p = loads(source.read_text("utf8"))
        if calculate(p)["status"] != "review":
            raise AssertionError("unexpected release on " + str(n))
        if int(p["quantity"]) < 0 or (
            "EA" in (p["unit"], p["stock_unit"]) and p["unit"] != p["stock_unit"]
        ):
            continue
        if any(
            all(t[k] == p[k] for k in ("part", "supplier", "stock_unit"))
            and t["effective"] <= p["as_of"]
            for t in p["terms"]
        ):
            escaped.append(n)
    compare(escaped, [6, 9], "unsafe control")
    return escaped


def decisions(tmp):
    packets = tmp / "packets.jsonl"
    expected = tmp / "truth.jsonl"
    counts = Counter()
    binary64 = 0
    shortfall = 0
    inputs_hash = sha256()
    with packets.open("wb") as data, expected.open("wb") as truth:
        for kind, p, want, evidence in oracle.cases():
            line = (compact(p) + "\n").encode()
            inputs_hash.update(line)
            counts[kind] += 1
            if kind == "boundary":
                wrong = 2 * ceil(float(p["quantity"]) / 24)
                binary64 += int(wrong != want["order_packs"])
                shortfall += 12 * (want["order_packs"] - wrong)
            data.write(line)
            truth.write((compact([want, evidence]) + "\n").encode())
    compare(binary64, 65, "binary64 control")
    compare(shortfall, 1560, "control piece shortfall")
    excess = 2 * ceil((4.2 / 0.7) / 2) - 6
    compare(excess, 2, "control excess packs")
    if counts.total() < 10_000:
        raise AssertionError("insufficient workload")
    results = tmp / "decisions.jsonl"
    typescript = tmp / "typescript.jsonl"
    rust = tmp / "rust.jsonl"
    ts_time = probe(packets, typescript)
    stats = Counter()
    with (
        packets.open("rb") as data,
        expected.open("rb") as truth,
        typescript.open("rb") as js,
        results.open("wb") as out,
    ):
        begin = perf_counter()
        for i, (row, truth_row, answer) in enumerate(
            zip(data, truth, js, strict=True), 1
        ):
            want, evidence = json.loads(truth_row)
            py = preview(loads(row.decode()))
            ts = json.loads(answer)
            stats[want["status"]] += 1
            for lang, view in (("python", py), ("typescript", ts)):
                result = view["result"]
                where = f"{lang} row {i}"
                compare(result, want, where)
                for field, value in evidence.items():
                    compare(view["explanation"][field], value, where + " " + field)
            compare(ts, py, f"complete explanation row {i}")
            out.write((compact(py["result"]) + "\n").encode())
        checking_time = round(perf_counter() - begin, 3)
    rust_time = wire(results, rust)
    display = tmp / "display.jsonl"
    display_time = probe(results, display, "--display")
    for name, source in (("rust", rust), ("typescript display", display)):
        with expected.open("rb") as truth, source.open("rb") as actual:
            for i, (row, answer) in enumerate(zip(truth, actual, strict=True), 1):
                compare(
                    json.loads(answer), json.loads(row)[0], f"{name} round-trip {i}"
                )
    return dict(
        inputs_sha256=inputs_hash.hexdigest(),
        cases=dict(counts),
        decisions=dict(stats),
        total=counts.total(),
        random_seed=oracle.SEED,
        binary64_boundary_misses=binary64,
        binary64_missing_pieces=shortfall,
        binary64_extra_length_packs=excess,
        unsafe_review_escapes=control(),
        verified={
            "python": counts.total(),
            "typescript": counts.total(),
            "typescript_read": counts.total(),
            "rust_read": counts.total(),
        },
        seconds=dict(
            node_file_pass=ts_time,
            display_file_pass=display_time,
            python_and_comparison=checking_time,
            cargo_and_wire=rust_time,
        ),
    )


def main():
    with TemporaryDirectory(prefix="quantity proof ") as directory:
        tmp = Path(directory)
        report = {
            "sizing": decisions(tmp),
            "mixed_units": mixed(tmp),
            "histories": histories(tmp),
            "boundary": edges(tmp),
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
