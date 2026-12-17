"""Fixed integer budgets and exact-priority ties, without label access."""
from bisect import bisect_left, bisect_right
from decimal import Decimal, localcontext
from fractions import Fraction
from math import isfinite
from .core import Allocation, AuditError, RULES
from .validation import decimal


def budget(n, rate):
    r = Fraction(decimal(rate))
    if type(n) is not int or n <= 0 or not 0 <= r <= 1:
        raise AuditError("require N > 0 and 0 <= rate <= 1")
    return (2 * r.numerator * n + r.denominator) // (2 * r.denominator)


def allocate(scores, cutoff, withholding) -> Allocation:
    if not isinstance(withholding, tuple) or len(withholding) != 2 or withholding[0] not in RULES:
        raise AuditError("expected (rule, rate)")
    rule, value = withholding
    n, rate = len(scores), str(decimal(value))
    k = budget(n, rate)
    if rule == "Random":
        partial = 0 < k < n
        return Allocation(rule, rate, k, (k / n,) * n, 0 if partial else k,
                          n if partial else 0, k if partial else 0, n)
    if rule == "Closest":
        # Do not let the default Decimal context merge distinct long decimals.
        with localcontext() as ctx:
            ctx.prec = 4096
            priority = [abs(s - cutoff) for s in scores]
        if isinstance(cutoff, float) and not all(map(isfinite, priority)):
            raise AuditError("binary64 distance overflow")
    else:
        priority = [(s.copy_negate() if isinstance(s, Decimal) else -s)
                    if rule == "Highest" or s < cutoff else None for s in scores]
    eligible = sorted(v for v in priority if v is not None)
    count = len(eligible)
    if count < k:
        return Allocation(rule, rate, k, None, 0, 0, 0, count)
    if k == 0:
        return Allocation(rule, rate, k, (0.0,) * n, 0, 0, 0, count)
    edge = eligible[k - 1]
    strict = bisect_left(eligible, edge)
    m, d = bisect_right(eligible, edge) - strict, k - strict
    share = d / m
    weights = tuple(0.0 if v is None or v > edge else share if v == edge else 1.0
                    for v in priority)
    return Allocation(rule, rate, k, weights, strict, m, d, count)
