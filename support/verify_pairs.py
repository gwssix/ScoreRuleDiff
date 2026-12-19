"""Independent aggregate checks, Python 3.11+, standard library only.
No ScoreRuleDiff imports, subject records, stored orderings or saved runs.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction as F
from itertools import accumulate, permutations, product
from math import comb, factorial
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent


def require(condition, what):
    if not condition:
        raise ValueError(what)


def stored(x):
    with localcontext() as ctx:
        ctx.prec = 34
        ctx.rounding = ROUND_HALF_EVEN
        return Decimal(x.numerator) / Decimal(x.denominator)


def residuals(q, side):
    """Integer multiplicities in ascending residual count order."""
    e, m, t, d = [int(q[side + "_" + key]) for key in ("E", "m", "t", "d")]
    require(0 <= t <= m and 0 <= d <= m and e >= t, "boundary")
    lo, hi = max(0, d - m + t), min(t, d)
    w = comb(t, lo) * comb(m - t, d - lo)
    counts = {e - lo: w}
    for j in range(lo, hi):
        numerator = w * (t - j) * (d - j)
        w, remainder = divmod(numerator, (j + 1) * (m - t - d + j + 1))
        require(remainder == 0 and w > 0, "integer recurrence")
        counts[e - j - 1] = w
    require(sum(counts.values()) == comb(m, d), "Vandermonde sum")
    mean = F(sum(x * a for x, a in counts.items()), sum(counts.values()))
    require(mean == e - (F(t * d, m) if m else 0), "marginal mean")
    return counts, mean


def disjoint(q):
    require(int(q["intersection_m"]) == int(q["intersection_t"]) == 0, "shared rows require joint analysis")
    left, ml = residuals(q, "left")
    right, mr = residuals(q, "right")
    keys = sorted(right)
    cumulative = [0] + list(accumulate(right[k] for k in keys))
    neg = pos = ties = 0
    for x, count in left.items():
        neg += count * cumulative[bisect_left(keys, x)]
        pos += count * (cumulative[-1] - cumulative[bisect_right(keys, x)])
        ties += count * right.get(x, 0)
    denom = sum(left.values()) * sum(right.values())
    require(neg + pos + ties == denom, "partition")
    a, z = min(right) - max(left), max(right) - min(left)
    require((a, mr - ml, z) == (int(q["delta_min"]), F(q["delta_mean_fraction"]), int(q["delta_max"])), "range")
    require(str(a < 0 < z) == q["both_signs"], "strict crossing")
    for num, k in ((neg, "lt"), (ties, "eq"), (pos, "gt")):
        require(stored(F(num, denom)) == Decimal(q[k]), "sign probability")
    reversal = q["lt"] if mr > ml else q["gt"] if mr < ml else ""
    require(q["reversal"] == reversal, "strict reversal")
    return a < 0 < z


def check_acute(records, expected):
    needed = set(product(["ED", "ICU"], [F(i, 20) for i in range(11)],
                         [("Closest", "Highest"), ("Closest", "Highest-below"),
                          ("Highest", "Highest-below")], ["fn", "fp"]))
    sub, both = Counter(), Counter()
    for q in records:
        rate, n = F(q["rate"]), int(q["n"])
        needed.remove((q["cohort"], rate, (q["left"], q["right"]), q["error"]))
        require((n * rate + F(1, 2)) // 1 == int(q["k"]), "budget")
        sub[q["subset"]] += 1
        shortage = q["cohort"] == "ED" and rate == F(1, 2) and q["right"] == "Highest-below"
        if shortage:
            require(q["status"] == "insufficient_candidates" and q["subset"] == "ineligible"
                    and all(not q[k] for k in ("lt", "gt", "eq", "reversal", "delta_min", "delta_max")), "shortage")
            continue
        require(q["status"] == "ok" and ((q["subset"] == "zero") == (rate == 0)), "availability")
        if disjoint(q):
            require((q["cohort"], q["error"], q["right"], q["left"]) == ("ED", "fp", "Highest", "Closest"), "case")
            both[q["subset"]] += 1
    require(not needed and sub == dict(zero=12, initial=106, posthoc=10, ineligible=4), "grid")
    require(both == {"initial": 1, "posthoc": 2} and sum(both.values()) == expected["both_signs"], "subsets")
    print("PASS 132 contrasts, 128 disjoint laws, 384 sign masses, 4 shortages")


def check_offsets(records, expected):
    total = Counter()
    for q in records:
        n = int(q["n"])
        u, v = int(q["neg_to_pos"]), int(q["pos_to_neg"])
        total.update(rows=n, decisions=u + v, output_rows=int(q["output_rows"]), weight_changes=q["weight_changes"])
        opposite = False
        for kind in ("fn", "fp"):
            up = F(q[kind + "_increases"])
            down = F(q[kind + "_decreases"])
            require(min(up, down) >= 0 and abs(up - down - F(q[kind + "_net_metric"])) <= F(1, 10**9),
                    "net contribution from aggregate decimal exports")
            if min(up, down) > 0:
                total[kind + "_offset"] += 1
                opposite = True
        total["opposing"] += opposite
    require(len(records) == expected["pairs"] == 37, "comparison count")
    require(all(v == expected[k] for k, v in total.items()), "row totals")
    print("PASS", len(records), "row comparisons,", total["opposing"], "with offsetting changes")


def check_small(expected):
    """Directly enumerate orders of up to six rows for canonical boundary pairs."""
    nums = Counter()
    for n in range(7):
        rows = tuple(range(n))
        orders = tuple(permutations(rows))
        for c in range(n + 1):
            for a in range(n - c + 1):
                b = n - a - c
                left = set(rows[:a + c])
                right = set(rows[a:])
                quota = lambda s: range(1, len(s)) if s else [0]
                for d, e in product(quota(left), quota(right)):
                    # Only membership matters after selecting the first d or e rows.
                    choices = Counter()
                    for order in orders:
                        l = frozenset([v for v in order if v in left][:d])
                        r = frozenset([v for v in order if v in right][:e])
                        choices[l, r] += 1
                    require(sum(choices.values()) == factorial(n), "number of orders")
                    for x, y, z in product(range(a + 1), range(c + 1), range(b + 1)):
                        errors = set(rows[:x] + rows[a:a + y] + rows[a + c:a + c + z])
                        joint = [(len(l & errors), len(r & errors)) for l, r in choices]
                        lsel, rsel = zip(*joint)
                        diffs = [i - j for i, j in joint]
                        outer = min(lsel) - max(rsel), max(lsel) - min(rsel)
                        nums["outer_not_sharp"] += outer != (min(diffs), max(diffs))
                        nums["permutation_case_pairs"] += factorial(n)
                        nums["cases"] += 1
    require(all(v == expected[k] for k, v in nums.items()) and nums["cases"] > 0, "synthetic counts")
    print("PASS", nums["cases"], "configurations,", nums["outer_not_sharp"], "with an unattainable outer endpoint")


def main():
    a = json.loads((HERE / "aggregate_data.json").read_bytes())
    b = json.loads((HERE / "paired_data.json").read_bytes())
    check_offsets(b["comparisons"], a["comparison"])
    check_acute(b["contrasts"], a["contrasts"])
    check_small(a["validation"]["synthetic"])


if __name__ == "__main__":
    main()
