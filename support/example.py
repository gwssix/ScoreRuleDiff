"""Synthetic examples for the ScoreRuleDiff manuscript. Python 3.11+, standard library and the selected wheel."""
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import permutations
from collections import Counter
from hashlib import sha256
from decimal import Decimal
import argparse
import csv
import json

import scorerulediff as s

BUILDS = {
    "16a9fc56be17b94ffaae0fdcac6e468208498df0ae25cfcd51a5207541534958": "public",
    "f10e134edf9cf7e002b3289aeb337c26e6919d85582ca489e61f47bc2d634254": "enhanced",
}
META = dict(task="toy", cohort="example", unit="row", positive_definition="one",
            window="index", model="demo", checkpoint="v1", fold="0", seed="1",
            scale="probability", transform="identity", precision="decimal")


def require(test, message):
    if not test:
        raise RuntimeError(message)


def build_role():
    pkg = Path(s.__file__).resolve().parent
    items = sorted((p.relative_to(pkg.parent).as_posix(), sha256(p.read_bytes()).hexdigest())
                   for p in pkg.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    digest = sha256(json.dumps(items, separators=(",", ":")).encode()).hexdigest()
    role = BUILDS.get(digest)
    require(role and s.__version__ == ("1.1.0" if role == "enhanced" else "1.0.0"), "Unexpected package build")
    require(hasattr(s, "contrast_bounds") == (role == "enhanced"), "Inconsistent interface")
    return role


def inputs(path, rows, split="test", labeled=True):
    path.mkdir()
    with (path / "scores.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["observation_id", "score"])
        writer.writerows((key, score) for key, score, _ in rows)
    if labeled:
        with (path / "labels.csv").open("x", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["observation_id", "y_true"])
            writer.writerows((key, label) for key, _, label in rows)
    s.register(path, dict(META, split=split), labeled=labeled)
    return path


def core(root):
    source = inputs(root / "source", [
        ("V1", ".80", 1), ("V2", ".50", 1), ("V3", ".20", 0), ("V4", ".59", 0)
    ], "validation")
    policy = s.freeze(source, target_sensitivity="0.90")
    require(policy.cutoff == Decimal("0.5"), "validation cutoff")
    first = [("A", ".375", 1), ("B", ".625", 0), ("C", ".875", 1), ("D", ".125", 0)]
    swapped = [("A", ".875", 1), ("B", ".625", 0), ("C", ".375", 1), ("D", ".125", 0)]
    data = [inputs(root / name, table) for name, table in
            (("before", first), ("permutation", first[::-1]), ("after", swapped))]
    runs = []
    for target in data:
        scored = s.load_scores(target)
        assigned = s.apply(scored, policy)
        run = s.evaluate(assigned, s.load_labels(target), out=root)
        ok = s.replay(run.path, inputs=target, source=source, out=root)
        require(ok["status"] == "PASS", "saved run did not replay")
        runs.append(run)
    a, permuted, b = runs
    different_file = s.replay(a.path, inputs=data[1], source=source, out=root)
    require(different_file["status"] == "FAIL", "reordered bytes must fail strict replay")
    same = s.compare(a, permuted)
    change = s.compare(a, b, allow_changes=("scores",))
    require(not same["changed_ids"] and not same["weight_changed_ids"], "reorder")
    require(a.metrics == b.metrics and a.metrics["remaining_fn"].value == 1, "net count")
    require(change["resolved_fn"] == ["A"] and change["introduced_fn"] == ["C"], "attribution")
    require(set(change["changed_ids"]) == {"A", "C"}, "transitions")
    tied = s.apply(s.load_scores(data[0]), policy, withholding=("Closest", ".25"))
    cost = s.evaluate(tied, s.load_labels(data[0])).metrics
    require(cost["remaining_fn"].value == cost["remaining_fp"].value == 0.5, "expected counts")
    return dict(cutoff="0.50", replays=3, reordered_replay=different_file["status"],
                reordered_changes=len(same["changed_ids"]), transitions=sorted(change["changed_ids"]),
                fn_resolved=change["resolved_fn"], fn_introduced=change["introduced_fn"],
                closest_fn=0.5, closest_fp=0.5)


def pair(folder, out):
    # BEGIN LISTING
    x = s.load_scores(folder)
    p = s.freeze(cutoff="0.50", reason="toy")
    a = s.apply(x, p, withholding=("Highest", ".20"))
    b = s.apply(x, p, withholding=("Random", ".20"))
    y = s.load_labels(folder)
    left = s.evaluate(a, y, out=out)
    right = s.evaluate(b, y, out=out)
    for run in (left, right):
        v = s.replay(run.path, inputs=folder, out=out)
        if v["status"] != "PASS":
            raise ValueError("replay failed")
    z = s.contrast_bounds(left, right, out=out)
    # END LISTING
    return left, right, z


def contrast(root):
    values = [("01", ".9", 0), ("1", ".9", 1), ("3", ".8", 0), ("4", ".1", 0), ("5", ".1", 0)]
    folder = inputs(root / "five", values)
    left, right, z = pair(folder, root)
    require(z["status"] == "ok" and z["reason"] == "complete", "missing contrast")
    saved = root / z["contrast_id"] / "contrast.json"
    require(z == json.loads(saved.read_bytes()), "saved contrast")
    support = Counter()
    for order in permutations(range(5)):
        high = next(j for j in order if j in (0, 1))
        random = order[0]
        # FP rows are 0 and 2. With one slot the difference is the FP saved by
        # Highest minus the FP saved by Random.
        support[int(high in (0, 2)) - int(random in (0, 2))] += 1
    require(support == {-1: 12, 0: 84, 1: 24}, "enumeration")
    require(z["bounds"]["min"] == min(support) and z["bounds"]["max"] == max(support), "support")
    require(z["bounds"]["mean"] == "0.1" and z["intersection"] == {"m": 2, "t": 1}, "mean or overlap")
    require(z["probability"] == {"lt": "0.1", "eq": "0.7", "gt": "0.2", "reversal": "0.1"}, "signs")
    self_check = s.contrast_bounds(left, left)
    require(self_check["reason"] == "expected_tie" and self_check["probability"]["eq"] == "1"
            and self_check["probability"]["reversal"] is None, "expected tie")
    require([self_check["bounds"][k] for k in ("outer_min", "min", "max", "outer_max")] == [-1, 0, 0, 1],
            "shared order versus separate extrema")
    return dict(replays=2, method=z["method"], ordered_counts=[support[j] for j in (-1, 0, 1)],
                mean=z["bounds"]["mean"], probability=z["probability"], self_range=[0, 0])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--contrast", action="store_true", help="Also run the enhanced-only example")
    args = ap.parse_args()
    role = build_role()
    if args.contrast and role != "enhanced":
        ap.error("The contrast requires the enhanced build. The archived release supports the core example.")
    with TemporaryDirectory(prefix="example-", dir=".") as path:
        root = Path(path)
        summary = dict(build=role, core=core(root))
        if args.contrast:
            summary["contrast"] = contrast(root)
        print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
