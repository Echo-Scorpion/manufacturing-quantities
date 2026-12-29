"""Deliberately break one safeguard at a time in a disposable source copy.

An assertion failure is required. A syntax error, missing fixture or zero tests
must never masquerade as detection of a broken implementation.
"""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .checks import ROOT

# name, source, original token, mutated token, test file, test filter
MUTATIONS = [
    (
        "floor demand",
        "engine.py",
        "ceil(required / pack)",
        "int(required / pack)",
        "test_contract.py",
        "all_examples",
    ),
    (
        "guess a conversion",
        "engine.py",
        'return "missing_conversion"',
        "return Fraction(1)",
        "test_contract.py",
        "all_examples",
    ),
    (
        "break date ties by position",
        "engine.py",
        "if len(winners) != 1:",
        "if not winners:",
        "test_contract.py",
        "all_examples",
    ),
    (
        "pool without authority",
        "planning.py",
        "[ready] if grant else ([item] for item in ready)",
        "[ready]",
        "test_planning.py",
        "no_implicit",
    ),
    (
        "reuse a stale grant",
        "planning.py",
        'len(lines) < 2 or canonical(authorization["scope"]) != canonical(lines)',
        "len(lines) < 2",
        "test_planning.py",
        "stale_or_partial",
    ),
    (
        "accept an excess receipt",
        "stock.py",
        "physical_packs <= ordered",
        "True",
        "test_stock.py",
        "reject_over",
    ),
    (
        "truncate a signed display",
        "exact.py",
        "round(q * 100)",
        "int(q * 100)",
        "test_contract.py",
        "all_examples",
    ),
    (
        "round down in TypeScript",
        "engine.ts",
        "(numerator + denominator - 1n) / denominator",
        "numerator / denominator",
        "sizing.test.mjs",
        "11-just",
    ),
    (
        "pool in the client",
        "planning.ts",
        "authorization ? [ready] : ready.map(x => [x])",
        "[ready]",
        "batch.test.mjs",
        "require separate authority",
    ),
    (
        "drop a term tie",
        "engine.ts",
        'tie ? "ambiguous_terms" : best',
        "best",
        "sizing.test.mjs",
        "09-two-current",
    ),
]


def run(root, lang, file, key):
    cmd = (
        [
            sys.executable,
            "-B",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-p",
            file,
            "-k",
            key,
        ]
        if lang == "py"
        else [
            "node",
            "--test",
            "--test-reporter=tap",
            f"--test-name-pattern={key}",
            f"tests/{file}",
        ]
    )
    return subprocess.run(cmd, cwd=root, capture_output=True, timeout=90)


def main():
    with TemporaryDirectory(prefix="quantity mutants ") as folder:
        temp = Path(folder)
        for pattern in (
            "manufacturing_quantities/*.py",
            "ts/*.ts",
            "tests/test_*.py",
            "tests/*.test.mjs",
            "demo/receiving.json",
            "demo/fractional.json",
            "examples/*/input.json",
            "expected/*.json",
            "package.json",
        ):
            for p in ROOT.glob(pattern):
                out = temp / p.relative_to(ROOT)
                out.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(p, out)
        checked = set()
        for name, file, before, after, suite, key in MUTATIONS:
            lang = file.split(".")[-1]
            module = (
                temp / ("ts" if lang == "ts" else "manufacturing_quantities") / file
            )
            s = module.read_text("utf8")
            if s.count(before) != 1:
                raise AssertionError(f"check the mutation site for {name}")
            if (suite, key) not in checked:
                baseline = run(temp, lang, suite, key)
                confirmed = b"Ran 1 test" if lang == "py" else b"# pass 1"
                if (
                    baseline.returncode
                    or confirmed not in baseline.stdout + baseline.stderr
                ):
                    raise AssertionError((name, baseline.stdout, baseline.stderr))
                checked.add((suite, key))
            try:
                module.write_text(s.replace(before, after), encoding="utf8")
                bad = run(temp, lang, suite, key)
                diagnostics = bad.stdout + bad.stderr
                if bad.returncode != 1 or b"AssertionError" not in diagnostics:
                    raise AssertionError(
                        f"{name} did not produce the expected assertion: {diagnostics!r}"
                    )
            finally:
                module.write_text(s, encoding="utf8")
            print("Detected:", name)
        print(f"Detected all {len(MUTATIONS)} mutations.")


if __name__ == "__main__":
    main()
