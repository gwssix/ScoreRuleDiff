"""Reproduce ScoreRuleDiff 1.1.0 directly from the extracted source, without installation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import hashlib
import json
import runpy
import sys

S = Path(__file__).resolve().parent
SOURCE = S.parent / "src"
EXPECTED = "f10e134edf9cf7e002b3289aeb337c26e6919d85582ca489e61f47bc2d634254"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def verify_package():
    root = SOURCE / "scorerulediff"
    files = list(root.rglob("*"))
    require(root.is_dir() and not root.is_symlink() and not any(q.is_symlink() for q in files),
            "Use the unmodified extracted source tree")
    entries = sorted((p.relative_to(SOURCE).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest())
                     for p in files if p.is_file() and "__pycache__" not in p.parts)
    fingerprint = hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()
    require(fingerprint == EXPECTED, "Unexpected package files")
    sys.path.insert(0, str(SOURCE))
    import scorerulediff as s
    require(Path(s.__file__).resolve().parent == root and s.__version__ == "1.1.0", "Unexpected import")
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--orders", action="store_true", help="Run all 357,504 paired score queries")
    ap.add_argument("--data", type=Path, help="Folder with the original public distributions")
    ap.add_argument("--receipt", type=Path, help="Save 185 condition aggregates to a new private JSON file")
    args = ap.parse_args()
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site and not sys.flags.optimize,
            "Use python -I -B -S support/reproduce.py")
    require(not args.receipt or (args.data and not args.receipt.exists()), "Use --data and a new receipt path")
    helper = runpy.run_path(str(S / "public_check.py"))
    raw = helper["verified_inputs"](args.data) if args.data else None
    s = verify_package()
    example = runpy.run_path(str(S / "example.py"))
    require(example["build_role"]() == "enhanced", "Wrong build")
    with TemporaryDirectory(prefix="srd-", dir=".") as tmp:
        root = Path(tmp)
        a, b = root/"core", root/"paired"
        a.mkdir()
        b.mkdir()
        result = dict(version=s.__version__, package=EXPECTED, core=example["core"](a),
                      contrast=example["contrast"](b))
        if args.data:
            result["public"], rows = helper["public_panels"](s, raw, root)
        if args.orders:
            run_orders(root, result)
        if args.receipt:
            with args.receipt.open("x", encoding="utf8") as stream:
                json.dump(rows, stream, sort_keys=True, allow_nan=False)
    print(json.dumps(result, sort_keys=True))


def run_orders(root, result):
    oracle = root/"expected.jsonl"
    generate = runpy.run_path(str(S / "verify_orders.py"))["summarize"]
    with oracle.open("xb") as stream:
        reference = generate(stream.write)
    actual = runpy.run_path(str(S / "compare_orders.py"))["verify"](oracle)
    require(reference["sha256"] == actual["input_sha256"] and actual["status"] == "PASS", "Reference mismatch")
    result["orders"] = actual


if __name__ == "__main__":
    main()
