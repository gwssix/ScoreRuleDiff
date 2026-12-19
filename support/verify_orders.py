"""Exact shared-order reference for a finite set of ScoreRuleDiff comparisons.
No estimator, installed package or saved output is used to generate expected values.
Python 3.11+. Rows are indexed in increasing score order. Tied positions remain distinct.
"""
import itertools as it
from collections import Counter
from math import factorial
from fractions import Fraction
import hashlib
import json

SCORES = (1, 3, 4, 5, 7)  # units of 1/8. The cutoff is four.
RULES = ("Random", "Closest", "Highest", "Highest-below")
PAIRS = tuple(it.combinations(RULES, 2))
METRICS = ("fn", "fp")


def mask(ids):
    return sum(1 << j for j in ids)


def selections(xs, k):
    # Enumerate the full shared order, then use stable sorting to keep that
    # relative order inside each priority class. Use integer arithmetic only.
    both = {p: Counter() for p in PAIRS}
    count = {q: [0] * len(xs) for q in RULES}
    for order in it.permutations(range(len(xs))):
        highest = sorted(order, key=lambda j: -xs[j])
        below = [j for j in highest if xs[j] < 4]
        close = sorted(order, key=lambda j: abs(xs[j] - 4))
        chosen = {}
        for q, eligible in zip(RULES, (order, close, highest, below)):
            if len(eligible) < k:
                continue
            chosen[q] = mask(eligible[:k])
            for j in eligible[:k]:
                count[q][j] += 1
        for pair, freq in both.items():
            l, r = pair
            if l in chosen and r in chosen:
                freq[chosen[l], chosen[r]] += 1
    total = factorial(len(xs))
    boundary = {q: {j for j, v in enumerate(vs) if 0 < v < total} for q, vs in count.items()}
    for pair, freq in both.items():
        l, r = (boundary[q] for q in pair)
        if not freq:
            kind = "shortage"
        elif not (l and r):
            kind = "empty_side"
        elif not l & r:
            kind = "disjoint"
        elif l == r:
            kind = "equal"
        elif l < r or r < l:
            kind = "nested"
        else:
            kind = "crossing"
        assert not freq or sum(freq.values()) == total
        yield pair, kind, freq


def signature(freq, errors):
    if not freq:
        return None
    # Residual R minus residual L equals errors removed on L minus those removed on R.
    support = Counter()
    vl, vr = set(), set()
    for (l, r), weight in freq.items():
        a = (l & errors).bit_count()
        b = (r & errors).bit_count()
        vl.add(a)
        vr.add(b)
        support[a - b] += weight
    bins = [sum(v for d, v in support.items() if (d > 0) - (d < 0) == sign) for sign in (-1, 0, 1)]
    return [min(support), max(support), sum(d*v for d, v in support.items()), *bins,
            min(vl)-max(vr), max(vl)-min(vr)]


def oracle():
    for n in (4, 5):
        for xs in it.combinations_with_replacement(SCORES, n):
            pos = mask(j for j, v in enumerate(xs) if v >= 4)
            negative = ((1 << n)-1) ^ pos
            orders = [list(selections(xs,k)) for k in range(n+1)]
            for y in range(1 << n):
                errors = (negative & y, pos & ~y)
                result = [[(kind, *(signature(freq, e) for e in errors))
                           for _, kind, freq in qs] for qs in orders]
                yield (xs, y, result)


def encode(item):
    return (json.dumps(item, separators=(',', ':'))+'\n').encode('ascii')


def summarize(emit=None):
    file_hash = hashlib.sha256()
    stats, kinds, overlaps = Counter(), Counter(), Counter()
    example = {}
    for record in oracle():
        xs, y, result = record
        encoded = encode(record)
        file_hash.update(encoded)
        if emit is not None:
            emit(encoded)
        stats['labelled_vectors'] += 1
        if y == 0:
            stats['multisets'] += 1
        for k, comparisons in enumerate(result):
            for (l, r), (kind, *records) in zip(PAIRS, comparisons):
                if y == 0:
                    kinds[kind] += 1
                for m, v in zip(METRICS, records):
                    stats['queries'] += 1
                    if v is None:
                        stats['shortage'] += 1
                        continue
                    stats['feasible'] += 1
                    mn, mx, weighted, lt, eq, gt, lo, hi = v
                    assert lo <= mn <= mx <= hi and lt+eq+gt == factorial(len(xs))
                    stats['two_signs'] += int(mn < 0 < mx)
                    stats['expected_tie'] += int(weighted == 0)
                    if (mn, mx) != (lo, hi):
                        stats['strictly_tighter'] += 1
                        overlaps[kind] += 1
                        if kind == 'nested' and mn < mx and weighted and not example:
                            example = dict(eighths=xs, labels=[(y >> j) & 1 for j in range(len(xs))],
                                           k=k, metric=m, left=l, right=r, limits=[mn,mx], outer=[lo,hi],
                                           mean=str(Fraction(weighted,lt+eq+gt)), counts=[lt,eq,gt])
    return dict(stats=dict(stats), boundary_pairs=dict(kinds), tighter_by_kind=dict(overlaps),
                crossing=kinds['crossing'], example=example, sha256=file_hash.hexdigest())


if __name__ == '__main__':
    print(json.dumps(summarize(), sort_keys=True))
