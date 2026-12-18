"""All run artifacts are committed together under a fresh, unguessable name."""
import csv
import shutil
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4
from .core import Run, SCHEMA, VERSION
from .threshold import policy_dict
from .validation import encode, sha


@contextmanager
def stage(out, prefix):
    root = Path(out)
    root.mkdir(parents=True,exist_ok=True)
    name = prefix + "-" + uuid4().hex
    temp, final = root/("."+name), root/name
    temp.mkdir()
    try:
        yield temp, final
        temp.rename(final)
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True)
        raise


def write_table(path, header, data):
    with path.open("w",encoding="utf-8",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(header)
        writer.writerows(data)


def details(run):
    r = run.rows
    s = r.scores
    for i,key in enumerate(s.ids):
        pred = r.decisions[i]
        w = None if r.allocation.weights is None else r.allocation.weights[i]
        y = None if run.labels is None else run.labels.values[key]
        valid = y is not None and w is not None
        yield (key,s.groups[i] if s.groups else "",s.values[i],pred,w,
               int(0 < w < 1) if w is not None else None, y,
               (1-w)*int(y==1 and not pred) if valid else None,
               (1-w)*int(y==0 and pred) if valid else None)


def artifacts(run: Run, directory: Path):
    a = run.rows.allocation
    (directory/"policy.json").write_bytes(encode(policy_dict(run.rows)))
    write_table(directory/"rows.csv",
                "observation_id group_id score decision weight partial_boundary y_true fn_contribution fp_contribution".split(),
                details(run))
    if run.labels is not None:
        coverage = run.metrics["coverage"].value
        write_table(directory/"metrics.csv",
                    "metric numerator denominator value unit status k coverage".split(),
                    ((k,m.numerator,m.denominator,m.value,m.unit,m.status,a.k,coverage)
                     for k,m in run.metrics.items()))


def save(run, out, reference):
    with stage(out,"run") as (temp, final):
        artifacts(run,temp)
        r, a = run.rows, run.rows.allocation
        record = dict(schema_version=SCHEMA, package_version=VERSION, run_id=final.name,
                      reference_run=reference, output=final.name, manifest=dict(r.scores.meta),
                      manifest_sha256=r.scores.manifest_hash,
                      labels_sha256=run.labels.digest if run.labels is not None else None,
                      source_manifest_sha256=r.policy.source.manifest_hash if r.policy.source else None,
                      source_labels_sha256=r.policy.source_labels_hash,
                      policy_sha256=sha((temp/"policy.json").read_bytes()),
                      results={p.name:sha(p.read_bytes()) for p in temp.glob("*.csv")},
                      allocation=dict(k=a.k,strict=a.strict,m=a.m,d=a.d,candidates=a.candidates,
                                      available=a.weights is not None))
        (temp/"record.json").write_bytes(encode(record))
    return replace(run,path=final)
