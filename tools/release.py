"""Build, exercise and copy local artifacts from an isolated source snapshot.

python -m tools.release runs all local CI checks. --smoke-only only tests
packaging and installations in a temporary tree, and exports nothing.
"""

from argparse import ArgumentParser
from email.parser import BytesParser
from hashlib import sha256
from html import escape
import json
import os
import re
from pathlib import Path
import shutil
import tarfile
from tempfile import TemporaryDirectory
import tomllib
from zipfile import ZipInfo, ZipFile, ZIP_DEFLATED

from .ci import ROOT, run, build, NPM, PYTHON, OFFLINE, CARGO
from .checks import compare

SOURCES = (ROOT / "tools/sources.txt").read_text("utf8").splitlines()
NOTICES = ("LICENSE", "NOTICE", "THIRD_PARTY.md")
APACHE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"][
    "version"
]
PREFIX = f"manufacturing-quantities-{VERSION}"


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def verify_notices(read, prefix=""):
    for name in NOTICES:
        if read(prefix + name) != (ROOT / name).read_bytes():
            raise AssertionError(f"changed or incomplete {prefix}{name}")


def verify_manifest():
    if not SOURCES or SOURCES != sorted(set(SOURCES)):
        raise ValueError("source manifest must be sorted and unique")
    for entry in SOURCES:
        path = Path(entry)
        if (
            path.as_posix() != entry
            or path.anchor
            or any(part.startswith(".") for part in path.parts)
            or not (ROOT / path).is_file()
            or (ROOT / path).resolve() != ROOT / path
        ):
            raise ValueError(f"expected regular project source: {entry}")
    compare(digest(ROOT / "LICENSE"), APACHE_SHA256, "standard Apache License 2.0")
    if "Copyright 2026 Echo-Scorpion" not in (ROOT / "NOTICE").read_text("utf8"):
        raise AssertionError("missing project copyright")
    verify_notices(lambda name: (ROOT / "rust" / name).read_bytes())
    for name, package in [
        (
            "python",
            tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"],
        ),
        ("npm", json.loads((ROOT / "package.json").read_text("utf8"))),
        (
            "rust",
            tomllib.loads((ROOT / "rust/Cargo.toml").read_text("utf8"))["package"],
        ),
    ]:
        compare(package["version"], VERSION, name + " version")
        compare(package["license"], "Apache-2.0", name + " license")


def snippets(source, language, minimum):
    blocks = []
    for relative in ("README.md", "docs/GUIDE.md"):
        text = (source / relative).read_text("utf8")
        blocks.extend(
            re.findall(r"^```" + language + r"\n([\s\S]*?)^```$", text, re.MULTILINE)
        )
    if len(blocks) < minimum:
        raise AssertionError(f"missing {language} documentation examples")
    return "\n\n".join(blocks)


def check_links(root):
    root = root.resolve()
    for path in (
        *root.glob("*.md"),
        *(root / "docs").glob("*.md"),
        *(root / "rust").glob("*.md"),
    ):
        for target in re.findall(r"\]\(([^\s)]+)\)", path.read_text("utf8")):
            if target.startswith(("https://", "#")):
                continue
            local = (path.parent / target.split("#")[0]).resolve()
            if not local.is_relative_to(root) or not local.exists():
                raise AssertionError(f"broken or external path {target} in {path.name}")


def snapshot(dest, archive):
    """Only copy project sources, public examples and tools. No host state."""
    verify_manifest()
    with ZipFile(archive, "x") as out:
        for name in SOURCES:
            relative = Path(name)
            path = ROOT / relative
            output = dest / relative
            output.parent.mkdir(exist_ok=True, parents=True)
            data = path.read_bytes()
            output.write_bytes(data)
            if relative.name == "cli.mjs":
                output.chmod(0o755)
            info = ZipInfo(relative.as_posix())
            info.external_attr = (
                0o100755 if relative.name == "cli.mjs" else 0o100644
            ) << 16
            out.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as packed:
        compare(packed.namelist(), SOURCES, "source contents")
        verify_notices(packed.read)


def check_command(source, consumer, *cli):
    for case in (
        "01-pairs-of-boxes",
        "06-conversion-absent",
        "11-just-over-a-pack",
        "13-negative-tie",
    ):
        answer = json.loads((source / "expected" / f"{case}.json").read_text("utf8"))
        result = json.loads(
            run(*cli, source / "examples" / case, cwd=consumer, silent=True)
        )
        compare(result, answer, f"installed CLI {case}")


def wheel(source, temp, out):
    pip = [
        PYTHON,
        "-m",
        "pip",
        "--isolated",
        "--disable-pip-version-check",
        "--no-cache-dir",
    ]
    run(
        *pip,
        "wheel",
        "--no-index",
        "--no-build-isolation",
        "--no-deps",
        "-w",
        out,
        ".",
        cwd=source,
    )
    artifact = out / f"manufacturing_quantities-{VERSION}-py3-none-any.whl"
    with ZipFile(artifact) as contents:
        info = f"manufacturing_quantities-{VERSION}.dist-info/"
        verify_notices(contents.read, info + "licenses/")
        meta = BytesParser().parsebytes(contents.read(info + "METADATA"))
        compare(meta["License-Expression"], "Apache-2.0", "wheel license")
        compare(sorted(meta.get_all("License-File")), sorted(NOTICES), "wheel notices")
        for name in contents.namelist():
            if not name.startswith(
                (
                    "manufacturing_quantities/",
                    f"manufacturing_quantities-{VERSION}.dist-info/",
                )
            ):
                raise AssertionError(f"unexpected wheel member {name}")
    consumer = temp / "python consumer"
    consumer.mkdir()
    run(PYTHON, "-m", "venv", "--without-pip", "env", cwd=consumer)
    scripts = consumer / "env" / ("Scripts" if os.name == "nt" else "bin")
    py = scripts / ("python.exe" if os.name == "nt" else "python")
    run(
        *pip,
        "--python",
        py,
        "install",
        "--no-index",
        "--no-deps",
        artifact,
        cwd=consumer,
    )
    check_command(
        source,
        consumer,
        scripts / ("quantity-plan.exe" if os.name == "nt" else "quantity-plan"),
    )
    # No checkout or user site in Python's import path.
    proof = json.loads(
        run(py, "-I", source / "demo/__main__.py", "--json", cwd=consumer, silent=True)
    )
    compare(
        [
            proof[k]
            for k in (
                "boundary",
                "held_for_review",
                "first_usable",
                "net",
                "events",
                "revised",
                "stale",
                "independent",
                "authorized",
                "measured",
            )
        ],
        [
            [2, 4],
            "missing_conversion",
            "18",
            "36",
            4,
            "30",
            True,
            ["24", "24"],
            ["24"],
            "39/2",
        ],
        "wheel journey",
    )
    compare(proof["replayed"], proof["first"], "wheel replay")
    compare(proof["replayed"]["received"], "48", "wheel initial order")
    sample = consumer / "guide.py"
    sample.write_text(
        "import sys, manufacturing_quantities as mq\nfrom pathlib import Path\n"
        "assert Path(mq.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())\n"
        + snippets(source, "python", 4),
        encoding="utf8",
    )
    run(py, "-I", sample, cwd=source)
    print("Wheel passed the isolated journey.")


def node_package(source, temp, out):
    run(
        NPM, "pack", *OFFLINE, "--loglevel=error", "--pack-destination", out, cwd=source
    )
    artifact = out / (PREFIX + ".tgz")
    with tarfile.open(artifact) as packed:
        verify_notices(lambda name: packed.extractfile(name).read(), "package/")
        meta = json.loads(packed.extractfile("package/package.json").read())
        compare(meta["license"], "Apache-2.0", "npm license")
        compare(meta["private"], True, "npm publication guard")
        for entry in packed.getnames():
            if not entry.startswith(
                (
                    "package/dist/",
                    "package/examples/",
                    "package/expected/",
                )
            ) and entry not in {
                "package/package.json",
                "package/SPEC.md",
                "package/README.md",
                "package/cli.mjs",
                "package/demo/receiving.json",
                "package/docs/CASES.md",
                "package/docs/GUIDE.md",
                "package/docs/BUILD.md",
                "package/docs/VERIFICATION.md",
                "package/CONTRIBUTING.md",
                "package/SECURITY.md",
                *("package/" + name for name in NOTICES),
                "package/demo/fractional.json",
            }:
                raise AssertionError(f"unexpected package member {entry}")
    consumer = temp / "node consumer"
    consumer.mkdir()
    (consumer / "package.json").write_text(
        '{"type":"module","private":true}', encoding="utf8"
    )
    run(NPM, "install", *OFFLINE, artifact, cwd=consumer)
    command = "quantity-check.cmd" if os.name == "nt" else "quantity-check"
    check_command(source, consumer, consumer / "node_modules/.bin" / command)
    shutil.copyfile(source / "tools/consumer.mts", consumer / "consumer.mts")
    shutil.copyfile(source / "demo/receiving.json", consumer / "receiving.json")
    run(
        "node",
        source / "node_modules/typescript/bin/tsc",
        "--strict",
        "--noEmit",
        "--target",
        "ES2022",
        "--module",
        "NodeNext",
        "--resolveJsonModule",
        "consumer.mts",
        cwd=consumer,
    )
    run("node", "consumer.mts", cwd=consumer)
    installed = consumer / "node_modules" / "manufacturing-quantities"
    check_links(installed.resolve())
    sample = consumer / "guide.mjs"
    sample.write_text(snippets(installed, "javascript", 1), encoding="utf8")
    run("node", sample, cwd=installed)


def crate(source, temp, out, target):
    run(
        "cargo",
        "package",
        *CARGO,
        "--allow-dirty",
        cwd=source,
        env={"CARGO_TARGET_DIR": str(target)},
    )
    folder = f"quantity-wire-{VERSION}"
    artifact = out / (folder + ".crate")
    shutil.copyfile(target / "package" / artifact.name, artifact)
    consumer = temp / "rust consumer"
    consumer.mkdir()
    with tarfile.open(artifact) as archive:
        verify_notices(lambda name: archive.extractfile(name).read(), folder + "/")
        manifest = archive.extractfile(folder + "/Cargo.toml").read()
        package = tomllib.loads(manifest.decode("utf8"))["package"]
        compare(package["license"], "Apache-2.0", "crate license")
        compare(package["publish"], False, "crate publication guard")
        entries = archive.getnames()
        if any(
            not item.startswith(folder + "/") or "/target/" in item for item in entries
        ):
            raise AssertionError("unexpected crate contents")
        archive.extractall(consumer, filter="data")
    (consumer / "Cargo.toml").write_text(
        '[package]\nname="local-reader"\nversion="0.0.1"\nedition="2021"\npublish=false\n'
        '[dependencies]\nquantity-wire={path="' + folder + '"}\n',
        encoding="utf8",
    )
    (consumer / "src").mkdir()
    shutil.copyfile(
        source / "expected/11-just-over-a-pack.json", consumer / "answer.json"
    )
    (consumer / "src/main.rs").write_text(
        """
use quantity_wire::{read,Decision};
fn main() {
    let Decision::Sized {required,whole_packs,order_packs,received,..} =
        read(include_str!("../answer.json")).unwrap() else { panic!("wrong outcome") };
    assert_eq!(required,"24000000000000000001/1000000000000000000");
    assert_eq!((whole_packs,order_packs,received.as_str()),(3,4,"48"));
    println!("Rust consumer preserved the boundary.");
}
""",
        encoding="utf8",
    )
    run(
        "cargo",
        "run",
        "--offline",
        "--quiet",
        cwd=consumer,
        env={"CARGO_TARGET_DIR": str(target)},
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--smoke-only", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="quantity release ") as directory:
        temp = Path(directory).resolve()
        source = temp / "source"
        out = temp / "out"
        # Keep all three Cargo invocations in the disposable tree even when
        # development normally uses a shared target directory.
        cargo_target = temp / "rust builds"
        out.mkdir()
        snapshot(source, out / (PREFIX + "-source.zip"))
        check_links(source)
        build(source, clean=True)
        if not args.smoke_only:
            run(
                PYTHON,
                "-m",
                "tools.ci",
                cwd=source,
                env={"CARGO_TARGET_DIR": str(cargo_target)},
            )
            shutil.copyfile(
                source / "artifacts/conformance.json", out / "conformance.json"
            )
        else:
            run("node", "tools/build-demo.mjs", cwd=source)
        shutil.copyfile(source / "artifacts/buyer.html", out / "buyer.html")
        html = (out / "buyer.html").read_text("utf8")
        for name in ("NOTICE", "LICENSE"):
            if escape((source / name).read_text("utf8"), quote=False) not in html:
                raise AssertionError(f"buyer walkthrough is missing {name}")
        wheel(source, temp, out)
        node_package(source, temp, out)
        crate(source, temp, out, cargo_target)
        print("Verified package licenses, notices and local consumers.")
        files = sorted(out.iterdir())
        if not args.smoke_only:
            target = ROOT / "artifacts"
            target.mkdir(exist_ok=True)
            if target.resolve() != target:
                raise RuntimeError("artifact directory must be local")
            manifest = out / "SHA256SUMS"
            manifest.write_text(
                "".join(f"{digest(path)}  {path.name}\n" for path in files),
                encoding="ascii",
                newline="\n",
            )
            for file in [*files, manifest]:
                dest = target / file.name
                if dest.resolve() != dest:
                    raise RuntimeError("refuse to overwrite linked artifact")
                shutil.copyfile(file, dest)
                compare(digest(file), digest(dest), dest.name)
            print("Verified artifacts in artifacts/.")
        print("Local smoke checks passed.")


if __name__ == "__main__":
    main()
