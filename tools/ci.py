"""Local CI commands for a clean source tree or a development checkout."""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
NPM = shutil.which("npm.cmd" if os.name == "nt" else "npm")
OFFLINE = (
    "--offline",
    "--ignore-scripts",
    "--no-audit",
    "--no-fund",
    "--no-update-notifier",
)
CARGO = ("--manifest-path", "rust/Cargo.toml", "--locked", "--offline")


def run(*args, cwd=ROOT, stdin=None, silent=False, env=None):
    command = [str(arg) for arg in args]
    print(
        "+",
        Path(command[0]).name,
        *[Path(arg).name if Path(arg).is_absolute() else arg for arg in command[1:]],
        flush=True,
    )
    result = subprocess.run(
        command,
        cwd=cwd,
        check=True,
        input=stdin,
        stdout=subprocess.PIPE if silent else None,
        env={
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "CARGO_NET_OFFLINE": "true",
            "CARGO_BUILD_JOBS": "1",
            "RAYON_NUM_THREADS": "1",
            "npm_config_offline": "true",
            **(env or {}),
        },
    )
    return result.stdout


def build(root=ROOT, clean=False):
    if not NPM:
        raise RuntimeError("missing npm")
    if clean:
        if (root / "node_modules").exists():
            raise RuntimeError("clean install only allowed in the fresh staging tree")
        run(NPM, "ci", *OFFLINE, cwd=root)
    run("node", "node_modules/typescript/bin/tsc", "-p", "tsconfig.json", cwd=root)


def main():
    for command in (
        [PYTHON, "--version"],
        ["node", "--version"],
        ["cargo", "--version"],
        ["rustc", "--version"],
    ):
        run(*command)
    run(
        PYTHON,
        "-m",
        "ruff",
        "check",
        "manufacturing_quantities",
        "app.py",
        "tools",
        "tests",
        "demo",
    )
    run(
        PYTHON,
        "-m",
        "ruff",
        "format",
        "--check",
        "manufacturing_quantities",
        "app.py",
        "tools",
        "tests",
        "demo",
    )
    build()
    run(PYTHON, "-m", "mypy", "--check-untyped-defs", "manufacturing_quantities")
    run(PYTHON, "verify.py")
    run(PYTHON, "verify.py", "--run", PYTHON, "app.py")
    run(PYTHON, "verify.py", "--run", "node", "cli.mjs")
    run(PYTHON, "-m", "tools.review")
    run(PYTHON, "-m", "unittest", "discover", "-s", "tests")
    run(PYTHON, "-m", "demo")
    run("node", "tools/build-demo.mjs")
    run("node", "--test", "--test-concurrency=1", "tests/*.test.mjs")
    run(PYTHON, "-m", "tools.mutations")
    run("cargo", "fmt", "--manifest-path", "rust/Cargo.toml", "--check")
    run("cargo", "clippy", *CARGO, "--all-targets", "--", "-D", "warnings")
    run("cargo", "test", *CARGO)
    report = json.loads(run(PYTHON, "-m", "tools.conformance", silent=True))
    path = ROOT / "artifacts" / "conformance.json"
    if path.resolve() != path:
        raise RuntimeError("refusing linked evidence output")
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2))
    print("Local checks passed.")


if __name__ == "__main__":
    main()
