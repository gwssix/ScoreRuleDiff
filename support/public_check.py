"""Run the core example and optionally the 37 public panels from a fixed public source ZIP.
Pure standard library plus the original ScoreRuleDiff code. No package install or network.
"""
from pathlib import Path
import argparse
import hashlib
import io
import json
import runpy
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ARCHIVES = {
    "77132f687ce650affda74933921fd03e9a281767235c4c48049fe9187968ec7f":
        "gwssix-ScoreRuleDiff-ad29a6e/src/scorerulediff/",
    "f236ffcfbefe2116f970aa01a321978eb50c8012d968e0024ea156efa1308e0f":
        "ScoreRuleDiff-1.0.0/src/scorerulediff/",
}
PACKAGE = "16a9fc56be17b94ffaae0fdcac6e468208498df0ae25cfcd51a5207541534958"


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def verified_source(path):
    ensure(path.is_file() and not path.is_symlink() and path.stat().st_size < 1000000, "source ZIP required")
    with path.open("rb") as handle:
        raw = handle.read(1000000)
    prefix = ARCHIVES.get(hashlib.sha256(raw).hexdigest())
    ensure(prefix, "source ZIP digest mismatch")
    return raw, prefix


def load_archive(verified, folder):
    raw, prefix = verified
    parent = folder/"src"
    tree = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in z.namelist():
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            dest = parent/"scorerulediff"/name[len(prefix):]
            ensure(dest.resolve().is_relative_to(parent.resolve()), "source path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = z.read(name)
            tree.append((dest.relative_to(parent).as_posix(), hashlib.sha256(data).hexdigest()))
            with dest.open("xb") as f:
                f.write(data)
    encoded = json.dumps(sorted(tree), separators=(",", ":")).encode()
    ensure(hashlib.sha256(encoded).hexdigest() == PACKAGE, "unexpected package contents")
    sys.path.insert(0, str(parent.resolve()))
    import scorerulediff as s
    ensure(Path(s.__file__).resolve().parent == (parent/"scorerulediff").resolve(), "package import")
    ensure(s.__version__ == "1.0.0" and not hasattr(s, "contrast_bounds"), "expected archived core")
    return s


def verified_inputs(raw):
    # The reader accepts two prespecified byte streams and a fixed numeric layout only.
    r = runpy.run_path(str(HERE/"panel_reader.py"))
    one = r["public_bytes"](raw, r["ARCHIVE"])
    two = r["public_bytes"](raw, r["RFILE"])
    return r, one, two


def public_panels(s, verified, base):
    r, one, two = verified
    data = r["read_abide"](r["strict_export"](one))
    data["two"], stored, _ = r["read_two"](two)
    panels = r["split"](data)
    observations, summary = [], []
    policy = s.freeze(cutoff="0.50", reason="fixed public example")
    for (model, j), items in panels.items():
        inp = base/f"panel-{len(observations)}"
        inp.mkdir()
        meta = r["metadata"](model, items[0].site if j else None)
        for target, field, values in [
                ("scores", "score", ((u.key, u.score) for u in items)),
                ("labels", "y_true", ((u.key, u.truth) for u in items))]:
            (inp/(target+".csv")).write_bytes(r["csvdata"](["observation_id", field], values))
        s.register(inp, meta)
        scores = s.load_scores(inp)
        labels = s.load_labels(inp)
        runs = {}
        for name in r["POLICIES"]:
            rule = None if name == "None" else (name, "0.20")
            applied = s.apply(scores, policy, withholding=rule)
            run = s.evaluate(applied, labels, out=base)
            replay = s.replay(run.path, inputs=inp, out=base)
            ensure(replay["status"] == "PASS", "replay failed")
            runs[name] = run
            a = applied.allocation
            m = {k: v.value for k, v in run.metrics.items()}
            observations.append(dict(model=model, panel=j, rule=name, candidates=a.candidates,
                                     available=a.weights is not None, strict=a.strict, m=a.m, d=a.d, **m))
        if j:
            continue
        decisions = runs["None"].rows.decisions
        if model == "two":
            ensure(all(stored[u.key] == p for u,p in zip(items,decisions,strict=True)), "saved calls")
        values = [r["LABELS"][model], str(runs["Closest"].rows.allocation.k),
                  str(sum(u.truth == p for u,p in zip(items,decisions,strict=True))),
                  str(sum(v == 0.5 for v in scores.values))]
        values += [format(factor*runs[q].metrics[m].value, ".2f")
                   for m, factor in [("mpr",100), ("fp_per_1000",1)]
                   for q in ("Random","Closest")]
        summary.append(dict(zip(r["TABLE_FIELDS"], values, strict=True)))
    expected = json.loads((HERE/"aggregate_data.json").read_bytes())["external"]["display"]
    ensure(summary == expected, "Table 3 discrepancy")
    feasible = sum(row["available"] for row in observations)
    ensure((len(observations),feasible) == (185,179), "unexpected availability")
    return dict(panels=len(panels), replays=len(observations), feasible=feasible,
                shortages=len(observations)-feasible, table3=summary), observations


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path, help="published ZIP, still compressed")
    ap.add_argument("--data", type=Path, help="directory with the two unmodified public distributions")
    ap.add_argument("--receipt", type=Path, help="optional new local JSON file with condition aggregates")
    args = ap.parse_args()
    ensure(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize,
           "run python -I -B -S public_check.py")
    ensure(not args.receipt or args.data, "a receipt requires --data")
    # Check every requested byte stream before import or example execution.
    source = verified_source(args.source)
    inputs = verified_inputs(args.data) if args.data else None
    with tempfile.TemporaryDirectory(dir=".", prefix="core-check-") as tmp:
        base = Path(tmp)
        s = load_archive(source, base)
        example = runpy.run_path(str(HERE/"example.py"))
        ensure(example["build_role"]() == "public", "archived example identity")
        output = dict(build="public", package=PACKAGE, core=example["core"](base))
        if inputs is not None:
            output["public"], rows = public_panels(s, inputs, base)
            if args.receipt:
                with args.receipt.open("x", encoding="utf8") as f:
                    json.dump(rows, f, sort_keys=True, allow_nan=False)
    print(json.dumps(output, sort_keys=True))


if __name__ == "__main__":
    main()
