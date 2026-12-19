"""Validate evaluated runs before deriving any rule contrast.

Saved runs are reconstructed from their own full rows. The original input bytes and
validation observations are only available to replay, which remains a separate check.
"""
import csv
import io
import re
from dataclasses import dataclass
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

from .core import RULES, SCHEMA, Allocation, AuditError, Labels, Policy, Rows, Run, Scores
from .metrics import evaluate
from .replay import read_policy, read_record
from .storage import details
from .threshold import EXPERIMENT, MATCH, apply, freeze, policy_dict
from .validation import check_manifest, decimal, number, sha

_ROW_HEADER = ("observation_id group_id score decision weight partial_boundary "
               "y_true fn_contribution fp_contribution").split()
_METRIC_HEADER = "metric numerator denominator value unit status k coverage".split()
_POLICY_FIELDS = set(("schema_version cutoff comparison reason target_sensitivity "
                      "source_manifest source_manifest_sha256 source_labels_sha256 "
                      "allow_transfer rule rate rounding ties precision").split())


@dataclass(frozen=True, slots=True)
class Snapshot:
    run_id: str | None
    rows: Rows
    labels: Labels | None
    policy: dict


def _require(condition, message):
    if not condition:
        raise AuditError(message)


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def _valid_key(value):
    return isinstance(value, str) and value and value.strip() == value and "\0" not in value


def _scores(scores):
    _require(isinstance(scores, Scores) and
             all(isinstance(seq, tuple) for seq in (scores.ids, scores.values, scores.groups)),
             "invalid score structure")
    check_manifest(dict(scores.meta))
    n = len(scores.ids)
    _require(n and len(scores.values) == n and len(scores.groups) in (0, n),
             "invalid score dimensions")
    _require(_digest(scores.manifest_hash), "invalid manifest digest")
    _require(all(map(_valid_key, scores.ids)) and len(set(scores.ids)) == n,
             "invalid observation keys")
    _require(all(map(_valid_key, scores.groups)), "invalid group keys")
    numeric = Decimal if scores.meta["precision"] == "decimal" else float
    for value in scores.values:
        _require(type(value) is numeric and number(value, scores.meta) == value,
                 "invalid score representation")


def _policy(p, meta):
    _require(p.keys() == _POLICY_FIELDS, "policy fields")
    _require(p["schema_version"] == SCHEMA and p["comparison"] == ">=" and
             p["rounding"] == "floor(r*N+0.5)" and
             p["ties"] == "equal expectation within exact boundary" and
             p["precision"] == meta["precision"], "policy contract")
    _require(isinstance(p["cutoff"], str) and isinstance(p["rate"], str) and
             p["rule"] in (*RULES, "None"), "policy parameters")
    number(p["cutoff"], meta)
    rate = decimal(p["rate"])
    _require(0 <= rate <= 1 and (p["rule"] != "None" or rate == 0), "invalid rate")
    reason = p["reason"]
    _require(isinstance(reason, str) and reason.strip() == reason and reason,
             "missing selection reason")
    src, goal = p["source_manifest"], p["target_sensitivity"]
    source_hash, labels_hash = p["source_manifest_sha256"], p["source_labels_sha256"]
    if src is None:
        _require(source_hash is None and labels_hash is None and goal is None and
                 p["allow_transfer"] == [], "invalid manual policy")
        return
    check_manifest(src)
    _require(src["split"] == "validation" and _digest(source_hash) and _digest(labels_hash)
             and src.get("labels_sha256", labels_hash) == labels_hash,
             "invalid selection source")
    _require(isinstance(goal, str) and 0 <= decimal(goal) <= 1 and
             reason == "largest observed cutoff meeting sensitivity",
             "invalid sensitivity policy")
    changes = {key for key in MATCH if src[key] != meta[key]}
    _require(changes <= EXPERIMENT and p["allow_transfer"] == sorted(changes),
             "invalid policy transfer")
    if src["cohort"] == meta["cohort"]:
        _require(src["positive_definition"] == meta["positive_definition"],
                 "positive definition mismatch")


def _checked_evaluation(rows, labels):
    if labels is not None:
        _require(isinstance(labels, Labels) and _digest(labels.digest) and
                 all(type(y) is int and y in (0, 1) for y in labels.values.values()),
                 "invalid labels")
    return evaluate(rows, labels)


def _memory(run):
    rows = run.rows
    _require(isinstance(rows, Rows) and isinstance(rows.policy, Policy)
             and isinstance(rows.allocation, Allocation), "invalid run structure")
    _scores(rows.scores)
    source = rows.policy.source
    if source is not None:
        _scores(source)
    p = policy_dict(rows)
    _policy(p, rows.scores.meta)
    # A sensitivity-derived cutoff must be an observed validation score.
    # Only replay can establish optimality using the original validation labels.
    if source is not None:
        _require(type(rows.policy.cutoff) is type(source.values[0])
                 and rows.policy.cutoff in source.values, "unobserved validation cutoff")
        if decimal(p["target_sensitivity"]) == 0:
            _require(rows.policy.cutoff == max(source.values), "invalid zero-target cutoff")
    a = rows.allocation
    _require(all(type(x) is int for x in (a.k, a.strict, a.m, a.d, a.candidates)),
             "invalid allocation counts")
    _require(all(type(y) is int for y in rows.decisions), "invalid decisions")
    _require(a.weights is None or all(type(w) is float for w in a.weights),
             "invalid weights")
    wh = None if a.rule == "None" else (a.rule, a.rate)
    expected = apply(rows.scores, rows.policy, withholding=wh, allow_transfer=rows.transfer_changes)
    _require(expected == rows, "inconsistent decisions or allocation")
    evaluated = _checked_evaluation(expected, run.labels)
    _require(evaluated.metrics == run.metrics, "inconsistent metrics")
    for name, metric in evaluated.metrics.items():
        actual = run.metrics[name]
        for field in ("numerator", "denominator", "value"):
            _require(type(getattr(actual, field)) is type(getattr(metric, field)),
                     "invalid metric type")
    return Snapshot(None, expected, run.labels, p)


def _read_csv(directory, record, name):
    data = (directory / name).read_bytes()
    _require(sha(data) == record["results"][name], "result digest mismatch")
    return data


def _table(data, header):
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", newline="") as f:
        reader = csv.reader(f, strict=True)
        _require(next(reader, None) == header, "invalid result header")
        for fields in reader:
            _require(len(fields) == len(header), "invalid result width")
            yield fields


def _check_table(data, header, expected):
    for row, original in zip_longest(_table(data, header), expected):
        _require(original is not None and row is not None and
                 row == ["" if x is None else str(x) for x in original],
                 "inconsistent saved result")


def _saved(directory):
    rec = read_record(directory)
    p = read_policy(directory, rec)
    meta = rec["manifest"]
    _policy(p, meta)
    data = _read_csv(directory, rec, "rows.csv")
    ids, values, groups, outcomes = [], [], [], {}
    labeled = rec["labels_sha256"] is not None
    for row in _table(data, _ROW_HEADER):
        key, group, score = row[:3]
        ids.append(key)
        values.append(number(score, meta))
        if group:
            groups.append(group)
        if labeled:
            _require(row[6] in ("0", "1"), "invalid saved label")
            outcomes[key] = int(row[6])
    scores = Scores(tuple(ids), tuple(values), tuple(groups), meta, rec["manifest_sha256"])
    del ids, values, groups
    _scores(scores)
    labels = Labels(outcomes, rec["labels_sha256"]) if labeled else None

    # Only reconstruct the target calculation. Keep the original policy for
    # provenance comparisons. Never infer validation labels from target rows.
    fixed = freeze(cutoff=p["cutoff"], reason=p["reason"])
    wh = None if p["rule"] == "None" else (p["rule"], p["rate"])
    rows = apply(scores, fixed, withholding=wh)
    a = rows.allocation
    _require(rec["allocation"] == dict(k=a.k, strict=a.strict, m=a.m, d=a.d,
                                        candidates=a.candidates, available=a.weights is not None),
             "allocation summary mismatch")
    rebuilt = _checked_evaluation(rows, labels)
    _check_table(data, _ROW_HEADER, details(rebuilt))
    if labeled:
        metrics = _read_csv(directory, rec, "metrics.csv")
        coverage = rebuilt.metrics["coverage"].value
        expected = ((k, v.numerator, v.denominator, v.value, v.unit, v.status, a.k, coverage)
                    for k, v in rebuilt.metrics.items())
        _check_table(metrics, _METRIC_HEADER, expected)
    else:
        _require(not (directory / "metrics.csv").exists(), "unexpected metrics")
    return Snapshot(rec["run_id"], rows, labels, p)


def snapshot(value):
    """Treat a Run with a path as a reference to disk, including mixed calls."""
    try:
        if isinstance(value, Run):
            if value.path is None:
                return _memory(value)
            value = value.path
        path = Path(value)
        directory = path.parent if path.name == "record.json" else path
        # In a saved run's working directory both "." and "record.json" have
        # an empty lexical parent name. Compare the actual directory to run_id.
        try:
            resolved = directory.resolve(strict=True)
        except RuntimeError:
            raise OSError("invalid contrast directory") from None
        return _saved(resolved)
    except AuditError:
        raise
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, csv.Error,
            RecursionError):
        raise AuditError("malformed contrast input") from None


def align(left, right):
    """Validate the rule-only contract and return right positions in left order."""
    l, r = left.rows, right.rows
    a, b = l.scores, r.scores
    _require(len(a.ids) == len(b.ids), "observation set mismatch")
    _require((left.labels is None) == (right.labels is None), "label availability mismatch")
    if left.labels is not None:
        _require(left.labels.values == right.labels.values, "label mismatch")
    # File bytes may differ solely through reordering. All protected fields stay fixed.
    raw = {"scores_sha256", "labels_sha256"}
    _require({k: v for k, v in a.meta.items() if k not in raw} ==
             {k: v for k, v in b.meta.items() if k not in raw}, "target metadata mismatch")
    for key in _POLICY_FIELDS - {"rule"}:
        x, y = left.policy[key], right.policy[key]
        if key in ("cutoff", "rate"):
            x, y = decimal(x), decimal(y)
        _require(x == y, "protected policy fields differ")
    _require(l.allocation.k == r.allocation.k, "quota mismatch")
    _require(bool(a.groups) == bool(b.groups), "group availability mismatch")
    if a.ids == b.ids:
        order = range(len(a.ids))
    else:
        positions = {key: j for j, key in enumerate(b.ids)}
        try:
            order = tuple(positions[key] for key in a.ids)
        except KeyError:
            raise AuditError("observation set mismatch") from None
    for i, j in enumerate(order):
        _require(a.values[i] == b.values[j] and l.decisions[i] == r.decisions[j],
                 "scores or decisions differ")
        _require(not a.groups or a.groups[i] == b.groups[j], "group mismatch")
    return order
