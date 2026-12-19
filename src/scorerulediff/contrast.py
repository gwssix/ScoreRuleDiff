"""Rule-only contrasts on complete, compatible runs. See docs/Contrast.md."""
from dataclasses import asdict
from decimal import Context, Decimal, MAX_EMAX, MIN_EMIN, ROUND_HALF_EVEN, localcontext
from uuid import uuid4

from ._contrast_bounds import from_runs
from ._contrast_input import align, snapshot
from ._contrast_probability import ProbabilityLimit, sign_mass
from .core import VERSION, AuditError
from .storage import stage
from .validation import decimal, decode, encode


def _decimal34(value):
    """Round an exact rational once, independently of the caller's decimal context."""
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN, Emin=MIN_EMIN, Emax=MAX_EMAX)):
        d = Decimal(value.numerator) / Decimal(value.denominator)
    if not d.is_finite() or (value and not d):
        raise ArithmeticError("invalid contrast precision")
    if d == 1:
        return "1"
    return str(d) if d else "0"


def _signs(mass, mean):
    lt, eq, gt = map(_decimal34, mass)
    # Compute direction from the exact expectation, never from its printed value.
    reversal = lt if mean > 0 else gt if mean < 0 else None
    if abs(Decimal(lt) + Decimal(eq) + Decimal(gt) - 1) > Decimal("2e-33"):
        raise ArithmeticError("rounded sign probabilities do not sum to one")
    return dict(lt=lt, eq=eq, gt=gt, reversal=reversal)


def _side(run):
    a = run.rows.allocation
    return dict(rule=a.rule, run_id=run.run_id, candidates=a.candidates,
                available=a.weights is not None, boundary=None)


def _result(left, right, metric, coupling):
    order = align(left, right)
    p = left.policy
    cutoff, rate = decimal(p["cutoff"]), decimal(p["rate"])
    result = dict(schema="contrast-1", package_version=VERSION, metric=metric,
                  direction="right_minus_left", coupling=coupling, unit="count",
                  assumptions="fixed_rows_uniform_shared_rank_per_metric",
                  n=len(order), k=left.rows.allocation.k,
                  rate=format(rate.normalize(), "f") if rate else "0",
                  cutoff=str(cutoff.normalize()) if cutoff else "0",
                  precision=p["precision"], left=_side(left), right=_side(right),
                  method="none", intersection=None, bounds=None, probability=None)
    if not (result["left"]["available"] and result["right"]["available"]):
        return dict(result, status="insufficient_candidates", reason="insufficient_candidates")
    if left.labels is None:
        return dict(result, status="labels_absent", reason="labels_absent")

    pair = from_runs(left, right, order, metric)
    result["left"]["boundary"] = asdict(pair.left)
    result["right"]["boundary"] = asdict(pair.right)
    result["intersection"] = dict(m=pair.common, t=pair.errors)
    limits = pair.limits()
    result["bounds"] = dict(
        outer_min=limits.outer_min, outer_max=limits.outer_max,
        min=limits.minimum, max=limits.maximum, mean=_decimal34(limits.mean),
        outer_min_attained=limits.minimum == limits.outer_min,
        outer_max_attained=limits.maximum == limits.outer_max,
        both_signs=limits.minimum < 0 < limits.maximum,
    )
    result["method"] = pair.method(limits)
    try:
        mass = sign_mass(pair, limits, result["method"])
    except ProbabilityLimit as limit:
        return dict(result, status="probability_limit", reason=str(limit))
    result.update(status="ok", reason="complete" if limits.mean else "expected_tie",
                  probability=_signs(mass, limits.mean))
    return result


def contrast_bounds(left, right, *, metric="remaining_fp", coupling="shared_rank", out=None) -> dict:
    """Bound the change in one residual error count, right minus left.

    Each argument is a Run, a saved run directory, or a path to record.json.
    Only the rule can differ. Shared ranks are uniform across observations.
    Select remaining_fp (default) or remaining_fn. Inspect status and reason
    before reading bounds or probability. Counts use the original sample.
    If out is given, read <out>/<contrast_id>/contrast.json for the same result.
    """
    if metric not in ("remaining_fp", "remaining_fn"):
        raise AuditError("unsupported contrast metric")
    if coupling != "shared_rank":
        raise AuditError("unsupported rank coupling")
    # Isolate ranking, normalization and rounding from ambient decimal settings.
    with localcontext(Context(prec=4096, rounding=ROUND_HALF_EVEN, Emin=MIN_EMIN, Emax=MAX_EMAX)):
        try:
            result = _result(snapshot(left), snapshot(right), metric, coupling)
        except OSError:
            raise OSError("contrast input could not be read") from None
    if out is None:
        return dict(result, contrast_id="contrast-" + uuid4().hex)
    try:
        with stage(out, "contrast") as (temp, final):
            result["contrast_id"] = final.name
            file = temp / "contrast.json"
            payload = encode(result)
            file.write_bytes(payload)
            saved = file.read_bytes()
            if saved != payload or decode(saved) != result:
                raise OSError("contrast write verification failed")
    except OSError:
        raise OSError("contrast output could not be saved") from None
    except (ValueError, TypeError):
        raise AuditError("invalid contrast output") from None
    return result
