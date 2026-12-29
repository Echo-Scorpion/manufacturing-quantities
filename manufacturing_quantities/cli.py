"""Directory adapter. stdout contains one UTF-8 response."""

import argparse
import json
from pathlib import Path
import sys

from .engine import calculate, preview
from .exact import MAX_BYTES, loads, require


def _decision(directory, explain):
    path = directory / "input.json"
    require(path.is_file() and not path.is_symlink(), "expected a regular input.json")
    with path.open("rb") as f:
        payload = f.read(MAX_BYTES + 1)
    require(len(payload) <= MAX_BYTES, "packet exceeds 1 MiB")
    packet = loads(payload.decode("utf-8-sig"))
    return (preview if explain else calculate)(packet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="+")
    parser.add_argument("--explain", action="store_true")
    parser.add_argument(
        "--batch",
        action="store_true",
        help="check up to 64 independent packets, one answer per line",
    )
    args = parser.parse_args()
    if len(args.directory) > (64 if args.batch else 1):
        parser.error("expected one directory, or up to 64 with --batch")
    answers = []
    try:
        for index, directory in enumerate(args.directory, 1):
            data = _decision(directory, args.explain)
            answers.append(json.dumps(data, ensure_ascii=False))
        sys.stdout.buffer.write(("\n".join(answers) + "\n").encode())
        return 0
    except (ValueError, OSError) as exc:
        print(f"quantity: packet {index}: {exc}", file=sys.stderr)
        return 2
