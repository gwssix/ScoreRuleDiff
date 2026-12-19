"""Recalculate displayed results from aggregate inputs only, using the Python standard library."""
from collections import Counter
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction as F
from math import comb
from pathlib import Path
import json

DATA = Path(__file__).with_name("aggregate_data.json")


def check(condition, label):
    if not condition:
        raise ValueError(label)


def rounded(f, places):
    with localcontext() as ctx:
        ctx.prec = 64
        value = Decimal(f.numerator) / f.denominator
        return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)


def boundary(x, side):
    e, t, m, d = (int(x[side + "_" + k]) for k in ("E", "t", "m", "d"))
    support = range(max(0, d - (m - t)), min(t, d) + 1)
    # Direct binomial products, without library probability or recurrence code.
    weights = {e - j: comb(t, j) * comb(m - t, d - j) for j in support}
    check(sum(weights.values()) == comb(m, d), "marginal mass")
    return weights


def reconstruct(record):
    check(record["status"] == "ok" and int(record["intersection_m"]) == 0, "disjoint boundaries required")
    left, right = boundary(record, "left"), boundary(record, "right")
    weights = Counter()
    for lvalue, count in left.items():
        for rvalue, other in right.items():
            weights[rvalue - lvalue] += count * other
    total = sum(weights.values())
    mass = {x: F(m, total) for x, m in weights.items()}
    mean = sum(k * v for k, v in mass.items())
    negative = sum(v for k, v in mass.items() if k < 0)
    positive = sum(v for k, v in mass.items() if k > 0)
    p = [negative, mass.get(0, F(0)), positive]
    check(sum(p) == 1 and mean > 0, "ED direction or mass")
    check(mean == F(record["delta_mean_fraction"]), "mean")
    check([min(mass), max(mass)] == [int(record[k]) for k in ("delta_min", "delta_max")], "endpoints")
    for target, name in zip(p, ("lt", "eq", "gt")):
        with localcontext() as ctx:
            ctx.prec = 34
            ctx.rounding = ROUND_HALF_EVEN
            check(Decimal(target.numerator) / target.denominator == Decimal(record[name]), name)
    check(record["lt"] == record["reversal"], "strict tail")
    return mass, mean, p


def quantile(mass, q):
    s = F(0)
    for value, probability in sorted(mass.items()):
        s += probability
        if s >= q:
            return value
    raise ValueError("invalid quantile")


def main():
    a = json.loads(DATA.read_bytes())
    x = a["breast"]
    for change in x["changes"]:
        check(change["up"] + change["down"] == change["switched"], "switch total")
        check(change["introduced_fp"] + change["resolved_fn"] == change["up"], "upward")
        check(change["introduced_fn"] + change["resolved_fp"] == change["down"], "downward")
    first, extra, both = [i["switched"] for i in x["changes"]]
    check(both == first + extra - 2 * x["canceled"], "two changes can cancel")
    for y in a["contributors"]:
        for k in ("fn", "fp"):
            net = F(y[k + "_increases"]) - F(y[k + "_decreases"])
            check(abs(net - F(y[k + "_net_metric"])) <= F(1, 10**9), "printed contribution sums")
    public = a["external"]
    for raw, display in zip(public["unrounded"], public["display"], strict=True):
        n, p, k = (int(raw[key]) for key in ("n", "p", "k"))
        check(int(raw["tp"]) + int(raw["tn"]) == int(display["correct"]), "correct")
        check(int(display["k"]) == k == (2 * n + 5) // 10, "20 percent budget")
        for field, den, factor, label in (("fn", p, 100, "mpr_pct"), ("fp", n, 1000, "fp_per_1000")):
            base = F(raw[field])
            difference = F(raw["mpr_diff_exact" if field == "fn" else "fp_diff_exact"])
            expected = base * F(n - k, n) * factor / den
            check(rounded(expected, 2) == Decimal(display["random_" + label]), "Random")
            check(rounded(expected + difference, 2) == Decimal(display["closest_" + label]), "Closest")
    for g in a["ed"]:
        mass, mean, probabilities = reconstruct(g)
        summary = next(v for v in a["ed_summary"] if v["rate"] == g["rate"])
        check(len(mass) == int(summary["support"]), "support")
        check(quantile(mass, F(1, 40)) == int(summary["lower_quantile_025"]), "lower quantile")
        check(quantile(mass, F(39, 40)) == int(summary["upper_quantile_975"]), "upper quantile")
        print("ED", g["rate"], min(mass), max(mass), "mean", float(mean), "P(delta<0)", float(probabilities[0]))
    for v in a["performance"]:
        for name in ("time", "peak"):
            # The reported medians and percentages are both independently rounded to six places.
            low, observed = F(v[name + "_baseline"]), F(v[name + "_median"])
            check(abs(100 * (1 - observed / low) - F(v[name + "_saving_pct"])) < F(11, 10**7),
                  "displayed percentage")
    print("PASS aggregate checks. Individual observations are not required.")


if __name__ == "__main__":
    main()
