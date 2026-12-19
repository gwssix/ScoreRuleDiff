"""Compare the enhanced build with a frozen score-level permutation reference.
Run with one dedicated CPython 3.11 environment. This is an optional, slower check.
"""
from pathlib import Path
from decimal import Decimal, localcontext
from collections import Counter
import hashlib
import itertools
import math
import json
import sys
import tempfile
import importlib.util

EXPECTED = "6ecb88b2dfaa2a28fb9cc093aee93e5914d7c51cb8a3dffda68a394945ff7e5c"
ENHANCED = "f10e134edf9cf7e002b3289aeb337c26e6919d85582ca489e61f47bc2d634254"
RULES = ("Random", "Closest", "Highest", "Highest-below")
INFO = dict(cohort="grid", task="binary", unit="row", positive_definition="one", window="synthetic",
            split="test", model="manual", checkpoint="grid", fold="0", seed="0",
            scale="probability", transform="identity", precision="decimal")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def installed():
    require(sys.flags.isolated and not sys.flags.optimize and sys.dont_write_bytecode, "Use -I -B with checks enabled")
    m = importlib.util.find_spec("scorerulediff")
    require(m is not None and m.origin, "An enhanced installation is required")
    pkg = Path(m.origin).resolve().parent
    records = sorted((p.relative_to(pkg.parent).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest())
                     for p in pkg.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    require(hashlib.sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest() == ENHANCED,
            "Unexpected package files")
    import scorerulediff as s
    require(s.__version__ == "1.1.0" and Path(s.__file__).resolve().parent == pkg, "Imported build changed")
    return s


def register_rows(s, folder, xs, y):
    n = len(xs)
    scores = ["observation_id,score"] + [f"{i},{e / 8}" for i, e in enumerate(xs)]
    labels = ["observation_id,y_true"] + [f"{i},{(y >> i) & 1}" for i in range(n)]
    for name, table in [("scores",scores), ("labels",labels)]:
        with (folder/(name+".csv")).open("x", encoding="ascii", newline="\n") as f:
            f.write("\n".join(table)+"\n")
    s.register(folder, INFO)
    return s.load_scores(folder), s.load_labels(folder)


def check(z, ref, n, k):
    require((z["n"], z["k"], z["direction"]) == (n, k, "right_minus_left"), "Dimensions")
    if ref is None:
        require(z["status"] == "insufficient_candidates" and z["bounds"] is None
                and z["probability"] is None, "Availability")
        return "shortage"
    mn, mx, w, a, b, c, lo, hi = ref
    require(z["status"] == "ok" and z["reason"] == ("complete" if w else "expected_tie"), "Status")
    require(a+b+c == math.factorial(n), "Multiplicity")
    with localcontext() as ctx:
        ctx.prec = 34
        ctx.rounding = "ROUND_HALF_EVEN"
        mean, lt, eq, gt = (Decimal(i)/(a+b+c) for i in (w, a, b, c))
    expect = dict(min=mn, max=mx, mean=mean, outer_min=lo, outer_max=hi, both_signs=mn < 0 < mx,
                  outer_min_attained=lo == mn, outer_max_attained=hi == mx)
    got = dict(z["bounds"])
    got["mean"] = Decimal(got["mean"])
    require(got == expect, "Bounds")
    p = {key: None if val is None else Decimal(val) for key, val in z["probability"].items()}
    require(p == dict(lt=lt, eq=eq, gt=gt, reversal=lt if w>0 else gt if w<0 else None), "Sign probabilities")
    return z["method"]


def verify(oracle):
    with oracle.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == EXPECTED, "Unexpected enumeration")
        f.seek(0)
        s = installed()
        policy = s.freeze(cutoff="0.5", reason="finite grid")
        methods, count = Counter(), 0
        seen = hashlib.sha256()
        for line in f:
            seen.update(line)
            xs, y, rows = json.loads(line)
            n = len(xs)
            with tempfile.TemporaryDirectory(dir=".", prefix="order-test-") as tmp:
                x, labels = register_rows(s, Path(tmp), xs, y)
                for k, per_k in enumerate(rows):
                    calls = {}
                    rate = str(Decimal(k)/n)
                    for q in RULES:
                        a = s.apply(x, policy, withholding=(q,rate))
                        calls[q] = s.evaluate(a, labels)
                    for (l,r), (_, fn, fp) in zip(itertools.combinations(RULES,2), per_k, strict=True):
                        for name, expected in (("fn",fn), ("fp",fp)):
                            z = s.contrast_bounds(calls[l], calls[r], metric="remaining_"+name)
                            methods[check(z, expected, n, k)] += 1
            count += 1
            if count % 1024 == 0:
                print("checked",count,"labelled vectors",flush=True)
    require(seen.hexdigest() == EXPECTED, "Enumeration changed during check")
    return dict(input_sha256=EXPECTED, installed=ENHANCED, vectors=count, methods=dict(methods),
                queries=sum(methods.values()), checked=sum(methods.values())-methods["shortage"], status="PASS")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        result = verify(Path(sys.argv[1]))
    else:
        require(len(sys.argv) == 1, "Expected zero or one argument")
        with tempfile.TemporaryDirectory(dir=".", prefix="orders-") as tmp:
            oracle = Path(tmp)/"orders.jsonl"
            import subprocess
            ref = Path(__file__).with_name("verify_orders.py")
            expr = "import runpy,sys; runpy.run_path(sys.argv[1])['summarize'](sys.stdout.buffer.write)"
            with oracle.open("xb") as f:
                subprocess.run([sys.executable, "-I", "-B", "-S", "-c", expr, str(ref)], stdout=f, check=True)
            result = verify(oracle)
    print(json.dumps(result, sort_keys=True))
