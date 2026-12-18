"""Raw bytes are hashed and parsed from the same snapshot."""
import csv
import hashlib
import io
import json
import math
import operator
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
from .core import AuditError, Labels, Scores, SCHEMA

FIELDS = "task cohort unit positive_definition window split model checkpoint fold seed scale transform precision".split()


def field_set(values):
    """Read an iterable of field names once, including single-pass iterators."""
    if isinstance(values, (str, bytes)):
        raise AuditError("expected an iterable of field names")
    try:
        fields = set(values)
    except TypeError:
        raise AuditError("invalid field names") from None
    if not all(isinstance(field, str) for field in fields):
        raise AuditError("expected string field names")
    return fields

# This subset is already bounded in [0,1], contains at most 101 digits and
# cannot underflow. Exponents, signs, other magnitudes and longer strings
# always take the general Decimal validation path.
_UNIT_LITERAL = re.compile(r"(?:0\.[0-9]{1,100}|1\.0{1,100}|[01])").fullmatch


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def decode(data: bytes) -> dict:
    def unique(pairs):
        result = dict(pairs)
        if len(pairs) != len(result):
            raise AuditError("duplicate JSON key")
        return result
    try:
        obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError):
        raise AuditError("invalid JSON") from None
    if not isinstance(obj, dict):
        raise AuditError("object required")
    return obj


def decimal(value) -> Decimal:
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", str(value)):
        raise AuditError("invalid numeric syntax")
    try:
        x = Decimal(str(value))
    except (ValueError, InvalidOperation):
        raise AuditError("invalid number") from None
    if not x.is_finite() or abs(x.adjusted()) > 1000 or len(x.as_tuple().digits) > 1000:
        raise AuditError("nonfinite or unsupported numeric precision")
    return x


def number(value, meta):
    if meta["precision"] == "binary64" and isinstance(value, str) and _UNIT_LITERAL(value):
        return float(value)
    x = decimal(value)
    if meta["scale"] == "probability" and not 0 <= x <= 1:
        raise AuditError("outside probability scale")
    if meta["precision"] == "decimal":
        return x
    value = float(x)
    if not math.isfinite(value) or (value == 0 and x != 0):
        raise AuditError("binary64 range")
    return value


def check_manifest(meta):
    if not isinstance(meta, dict):
        raise AuditError("manifest object required")
    required = set(FIELDS) | {"schema_version", "scores_sha256"}
    if not required <= meta.keys() or meta.keys() - required - {"labels_sha256"}:
        raise AuditError("manifest fields")
    if any(not isinstance(v, str) or not v.strip() or v != v.strip() for v in meta.values()):
        raise AuditError("manifest requires nonempty strings")
    if meta["schema_version"] != SCHEMA:
        raise AuditError("schema version")
    if meta["precision"] not in ("binary64", "decimal"):
        raise AuditError("score precision")
    if meta["scale"] not in ("probability", "logit", "real"):
        raise AuditError("score scale")
    if meta["split"] not in ("validation", "test", "external"):
        raise AuditError("split")
    for k in ("scores_sha256", "labels_sha256"):
        if k in meta and not re.fullmatch("[0-9a-f]{64}", meta[k]):
            raise AuditError("invalid digest")


def register(directory, metadata: dict, *, labeled=True) -> Path:
    """Create a manifest once at ingestion, never silently rehash a changed input."""
    root = Path(directory)
    if set(metadata) != set(FIELDS):
        raise AuditError("metadata fields")
    meta = dict(metadata, schema_version=SCHEMA,
                scores_sha256=sha((root / "scores.csv").read_bytes()))
    if labeled:
        meta["labels_sha256"] = sha((root / "labels.csv").read_bytes())
    check_manifest(meta)
    path = root / "manifest.json"
    if path.exists() and path.read_bytes() == encode(meta):
        return path
    with path.open("xb") as stream:
        stream.write(encode(meta))
    return path


def _table(data, value_name, *, labels=None):
    # Decode incrementally from the very same bytes used by SHA-256.
    # No second file read or permanent identifier cache.
    stream = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="")
    try:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        names = set(header)
        required = {"observation_id", value_name}
        if len(header) != len(names) or not (names == required or
                value_name == "score" and names == required | {"group_id"}):
            raise AuditError("invalid CSV columns")
        width = len(header)
        key_at = header.index("observation_id")
        value_at = header.index(value_name)
        group_at = header.index("group_id") if width == 3 else None
        # The label consumer inserts each validated key before resuming.
        seen = set() if labels is None else labels
        for n, values in enumerate(reader, 2):
            if len(values) != width:
                raise AuditError(f"missing or malformed fields at row {n}")
            key = values[key_at]
            group = values[group_at] if group_at is not None else None
            if not key or key.strip() != key or "\0" in key or (
                group is not None and (not group or group.strip() != group or "\0" in group)
            ):
                raise AuditError(f"missing or malformed fields at row {n}")
            if key in seen:
                raise AuditError(f"duplicate ID at row {n}")
            if labels is None:
                seen.add(key)
            # Full-match numeric grammar or binary label membership below
            # rejects whitespace, empty values and NUL in the value column.
            yield key,values[value_at],group
        if not seen:
            raise AuditError("empty table")
    except (csv.Error, UnicodeError):
        raise AuditError("invalid CSV encoding or quoting") from None
    finally:
        stream.close()


def load_scores(directory) -> Scores:
    """Read and validate a registered score snapshot without opening labels."""
    root = Path(directory)
    raw = (root / "manifest.json").read_bytes()
    meta = decode(raw)
    check_manifest(meta)
    data = (root / "scores.csv").read_bytes()
    if sha(data) != meta["scores_sha256"]:
        raise AuditError("scores SHA-256")
    ids, scores, groups = [], [], []
    group_keys = {}
    for key,value,group in _table(data, "score"):
        ids.append(key)
        scores.append(number(value, meta))
        if group is not None:
            groups.append(group_keys.setdefault(group, group))
    return Scores(tuple(ids), tuple(scores), tuple(groups), MappingProxyType(meta), sha(raw))


def load_labels(directory) -> Labels:
    """Parse binary labels by unique observation ID for a later exact join."""
    data = (Path(directory) / "labels.csv").read_bytes()
    labels = {}
    for key,value,_ in _table(data, "y_true", labels=labels):
        if value not in ("0", "1"):
            raise AuditError("binary label required")
        labels[key] = 1 if value == "1" else 0
    return Labels(MappingProxyType(labels), sha(data))


def ordered_keys(ids, values):
    """Exact equality to the keys of a mapping proves uniqueness as well."""
    return len(ids) == len(values) and all(map(operator.eq, ids, values))


def aligned(scores: Scores, labels: Labels):
    ordered = ordered_keys(scores.ids, labels.values)
    if not ordered and (len(scores.ids) != len(labels.values)
                        or set(scores.ids) != labels.values.keys()):
        raise AuditError("label ID set mismatch")
    if labels.digest != scores.meta.get("labels_sha256", labels.digest):
        raise AuditError("labels SHA-256")
    if ordered:
        return tuple(labels.values.values())
    return tuple(labels.values[i] for i in scores.ids)
