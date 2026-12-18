"""Strict byte checks precede reconstruction. Never trust paths from a record."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from .core import SCHEMA, VERSION, AuditError
from .metrics import evaluate
from .storage import artifacts, stage
from .threshold import apply, freeze
from .validation import decode, encode, load_scores, load_labels, check_manifest, sha

ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError)


def _check(ok, reason):
    if not ok:
        raise AuditError(reason)


def _bytes(path, digest, field):
    raw = path.read_bytes()
    _check(sha(raw)==digest,field+" SHA-256")
    return raw


def read_record(directory):
    rec = decode((directory/"record.json").read_bytes())
    fields = {
        "schema_version", "package_version", "run_id", "output", "reference_run",
        "manifest", "manifest_sha256", "labels_sha256", "source_manifest_sha256",
        "source_labels_sha256", "policy_sha256", "results", "allocation",
    }
    _check(rec.keys() == fields, "record fields")
    ref = rec["reference_run"]
    _check(ref is None or (isinstance(ref, str) and ref.strip()), "reference_run")
    a = rec["allocation"]
    counts = {"k", "strict", "m", "d", "candidates"}
    _check(isinstance(a, dict) and a.keys() == counts | {"available"}
           and type(a["available"]) is bool
           and all(type(a[k]) is int and a[k] >= 0 for k in counts), "allocation fields")
    _check(rec["schema_version"]==SCHEMA,"schema_version")
    _check(rec["package_version"]==VERSION,"package_version")
    _check(rec["run_id"]==directory.name==rec["output"],"run_id")
    check_manifest(rec["manifest"])
    expected={"rows.csv"} if rec["labels_sha256"] is None else {"rows.csv","metrics.csv"}
    results = rec["results"]
    _check(isinstance(results, dict) and results.keys() == expected, "result inventory")
    digests = [rec["manifest_sha256"], rec["policy_sha256"], *results.values()]
    if rec["labels_sha256"] is not None:
        digests.append(rec["labels_sha256"])
        _check(rec["labels_sha256"] == rec["manifest"].get("labels_sha256", rec["labels_sha256"]),
               "label registration")
    if rec["source_manifest_sha256"] is not None or rec["source_labels_sha256"] is not None:
        digests.extend([rec["source_manifest_sha256"], rec["source_labels_sha256"]])
    _check(all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) for h in digests),
           "record digests")
    return rec


def read_policy(directory, rec):
    p=decode(_bytes(directory/"policy.json",rec["policy_sha256"],"policy"))
    _check(p["schema_version"]==SCHEMA,"policy version")
    _check(p["source_manifest_sha256"]==rec["source_manifest_sha256"] and
           p["source_labels_sha256"]==rec["source_labels_sha256"],"source registration")
    return p


def check_files(directory, rec):
    for name, digest in rec["results"].items():
        _bytes(directory/name,digest,name)


def _input(directory, expected, digest, labels, prefix):
    raw=(directory/"manifest.json").read_bytes()
    current=decode(raw)
    _check(current.keys() == expected.keys(), prefix+" manifest fields")
    diff=sorted(k for k in expected if current[k]!=expected[k])
    _check(not diff,prefix+" manifest fields "+",".join(diff))
    _check(sha(raw)==digest,prefix+" manifest SHA-256")
    _bytes(directory/"scores.csv",expected["scores_sha256"],prefix+" scores")
    if labels is not None:
        _bytes(directory/"labels.csv",labels,prefix+" labels")


def rebuild(directory, rec, policy, inputs, source):
    if policy["source_manifest"] is not None:
        p=freeze(source,target_sensitivity=policy["target_sensitivity"])
    else:
        p=freeze(cutoff=policy["cutoff"],reason=policy["reason"])
    wh=None if policy["rule"]=="None" else (policy["rule"],policy["rate"])
    rows=apply(load_scores(inputs),p,withholding=wh,allow_transfer=policy["allow_transfer"])
    _check(rows.scores.manifest_hash==rec["manifest_sha256"],"input changed during replay")
    labels=load_labels(inputs) if rec["labels_sha256"] is not None else None
    if labels is not None:
        _check(labels.digest==rec["labels_sha256"],"label change during replay")
    a=rows.allocation
    _check(rec["allocation"]==dict(k=a.k,strict=a.strict,m=a.m,d=a.d,candidates=a.candidates,
                                   available=a.weights is not None),"boundary summary")
    run=evaluate(rows,labels)
    with TemporaryDirectory(dir=directory) as tmp:
        root=Path(tmp)
        artifacts(run,root)
        _bytes(root/"policy.json",rec["policy_sha256"],"recomputed policy")
        check_files(root,rec)
    return run


def replay(record, *, inputs, source=None, out=None) -> dict:
    """A failed check yields FAIL with the responsible stage, never a new baseline."""
    path=Path(record)
    directory=path.parent if path.name=="record.json" else path
    steps=dict.fromkeys(("record","target","policy","source","saved_results","recalculation"),"NOT VERIFIED")
    result=dict(status="FAIL",steps=steps,reason=None)
    with stage(out if out is not None else directory.parent,"check") as (temp,final):
        step="record"
        try:
            rec=read_record(directory)
            result["reference_run"]=rec["run_id"]
            steps[step]="PASS"
            step="target"
            _input(Path(inputs),rec["manifest"],rec["manifest_sha256"],rec["labels_sha256"],step)
            steps[step]="PASS"
            step="policy"
            p=read_policy(directory,rec)
            steps[step]="PASS"
            step="source"
            if p["source_manifest"] is not None:
                _check(source is not None,"source required")
                _input(Path(source),p["source_manifest"],rec["source_manifest_sha256"],
                       rec["source_labels_sha256"],step)
                steps[step]="PASS"
            else:
                _check(source is None,"unexpected source")
                result["source_required"]=False
            step="saved_results"
            check_files(directory,rec)
            steps[step]="PASS"
            step="recalculation"
            rebuild(temp,rec,p,inputs,source)
            steps[step]="PASS"
            result["status"]="PASS"
        except ERRORS as exc:
            steps[step]="FAIL"
            result["reason"]=str(exc) if isinstance(exc,AuditError) else type(exc).__name__
        (temp/"validation.json").write_bytes(encode(result))
    return dict(result,path=str(final/"validation.json"))
