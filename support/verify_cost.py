"""Recompute descriptive medians from the saved synthetic benchmark runs."""
from collections import defaultdict
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path
import csv
import json

HERE = Path(__file__).resolve().parent
METHODS = ("pilot", "legacy_aggregate", "legacy_id")


def check(ok):
    if not ok:
        raise ValueError("Unexpected benchmark layout or value")


def median(values):
    _, _, a, b, _, _ = sorted(values)
    return F(a+b, 2)


def measure(rows, field, factor):
    orders = []
    for i in range(1,7):
        batch = sorted((r for r in rows if int(r["repetition"]) == i), key=lambda r: int(r["position"]))
        check([int(r["position"]) for r in batch] == [1,2,3])
        orders.append({r["method"]: int(r[field]) for r in batch})
    check(set(map(tuple, orders)) == set(permutations(METHODS)))
    check(all(n>0 for b in orders for n in b.values()))
    series = {k: [r[k] for r in orders] for k in METHODS}
    ref = lambda d: min(d[m] for m in METHODS[1:])
    save = lambda d: 100*(1-F(d["pilot"],ref(d)))
    midpoint = {k:median(s) for k,s in series.items()}
    paired = list(map(save, orders))
    return dict(median=midpoint["pilot"]/factor, baseline=ref(midpoint)/factor,
                saving_pct=save(midpoint), lower_runs=sum(d>0 for d in paired),
                paired_min=min(paired), paired_max=max(paired))


def calculate():
    with (HERE/"benchmark.csv").open(encoding="utf-8-sig", newline="") as fp:
        rows = list(csv.DictReader(fp,strict=True))
    expected = json.loads((HERE/"aggregate_data.json").read_bytes())["performance"]
    check(len(rows)==144 and len(expected)==8)
    groups = defaultdict(list)
    def key(r):
        return tuple(r[k] for k in ("build","n","left","right"))
    for v in rows:
        groups[key(v)].append(v)
    check(len(groups)==8 and set(groups)==set(map(key,expected)))
    output = []
    for e in expected:
        g = groups[key(e)]
        check(len(g) == 18)
        result = {k:e[k] for k in ("build","n","left","right")}
        for name,field,scale in [("time","elapsed_ns",10**6),("peak","peak_bytes",2**20)]:
            vals = measure(g,field,scale)
            for k,v in vals.items():
                if k.startswith("paired_"):
                    continue
                got = F(e[name+"_"+k])
                check((got==v) if k=="lower_runs" else abs(got-v) <= F(1,2000000))
            result[name] = vals
        output.append(result)
    return output


if __name__ == "__main__":
    for q in calculate():
        print(q["build"], q["n"], q["left"], q["right"])
        for name in ("time", "peak"):
            v = q[name]
            print(name, f'median saving {float(v["saving_pct"]):.2f}%,',
                  f'within-order range {float(v["paired_min"]):.2f}% to {float(v["paired_max"]):.2f}%,',
                  f'lower in {v["lower_runs"]}/6 orders')
    print("PASS 144 measurements, eight task groups")
