"""Fast local fixture feedback. Each CLI still reads a private copy per case."""

import argparse
from itertools import batched
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp

import verify

from .checks import ROOT

PROGRAMS = {
    "python": [sys.executable, str(ROOT / "app.py")],
    "node": ["node", str(ROOT / "cli.mjs")],
}


def fixtures(root):
    folders = {p.name: p for p in (root / "examples").iterdir() if p.is_dir()}
    answers = {p.stem: p for p in (root / "expected").glob("*.json")}
    if not folders or folders.keys() != answers.keys():
        raise ValueError("each example must have exactly one answer")
    for name, folder in sorted(folders.items()):
        files = sorted(folder.iterdir())
        if not files or any(not f.is_file() or f.is_symlink() for f in files):
            raise ValueError(f"invalid input files for {name}")
        for f in files:
            verify.parse_file(f)
        answer = verify.parse_file(answers[name])
        if type(answer) is not dict or not answer:
            raise ValueError(f"invalid answer for {name}")
        yield name, files, answer


def check_group(program, group):
    with TemporaryDirectory(prefix="separate packets ") as tmp:
        paths = []
        for _, files, _ in group:
            directory = Path(mkdtemp(dir=tmp))
            for f in files:
                shutil.copyfile(f, directory / f.name)
            paths.append(directory)
        result = subprocess.run(
            [*program, "--batch", *paths], cwd=ROOT, capture_output=True, timeout=30
        )
        if result.returncode:
            raise ValueError(result.stderr.decode("utf8", "replace")[:600])
        # Split by the JSON line separator only. A label may contain U+2028.
        lines = result.stdout.removesuffix(b"\n").split(b"\n")
        if len(lines) != len(group):
            raise ValueError(f"expected {len(group)} results, received {len(lines)}")
        for (name, files, answer), line, directory in zip(
            group, lines, paths, strict=True
        ):
            verify.compare(answer, verify.load(line.decode("utf-8-sig")), name)
            children = list(directory.iterdir())
            if any(not p.is_file() or p.is_symlink() for p in children):
                raise ValueError("unexpected file type " + name)
            if {p.name: p.read_bytes() for p in children} != {
                p.name: p.read_bytes() for p in files
            }:
                raise ValueError("changed packet " + name)
        if set(Path(tmp).iterdir()) != set(paths):
            raise ValueError("unexpected items outside a packet")


def check(root, host="both"):
    cases = list(fixtures(root))
    for name, program in PROGRAMS.items():
        if host not in (name, "both"):
            continue
        for group in batched(cases, 64):
            check_group(program, group)
        print(f"{name} {len(cases)}/{len(cases)} independent cases matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite",
        type=Path,
        default=ROOT,
        help="folder containing examples/ and expected/",
    )
    parser.add_argument("--host", choices=["python", "node", "both"], default="both")
    args = parser.parse_args()
    check(args.suite.resolve(), args.host)
