"""Compare two outcomes by ID, never by the physical order of their rows."""
import csv
from dataclasses import replace
from pathlib import Path
from .core import AuditError, Run
from .replay import check_files, read_policy, read_record
from .storage import details, stage, write_table
from .threshold import policy_dict, EXPERIMENT
from .validation import encode, field_set, number, decimal, ordered_keys


def _index(data,meta):
    result={}
    for row in data:
        key,group,score,pred,w,_,y,fn,fp=row
        if not key or key in result:
            raise AuditError("invalid comparison keys")
        if w is None or w=="":
            raise AuditError("insufficient candidates")
        result[key]=(group,number(score,meta) if isinstance(score,str) else score,int(pred),float(w),
                     None if y in (None,"") else int(y),
                     None if fn in (None,"") else float(fn),
                     None if fp in (None,"") else float(fp))
    if not result:
        raise AuditError("empty run")
    return result


def _open(run):
    if isinstance(run, Run):
        if run.path is None:
            m=run.rows.scores.meta
            return (None,m,policy_dict(run.rows),run.rows.allocation.k,
                    _index(details(run),m),run.labels.digest if run.labels else None)
        run=run.path
    directory=Path(run)
    if directory.name=="record.json":
        directory=directory.parent
    rec=read_record(directory)
    check_files(directory,rec)
    policy=read_policy(directory,rec)
    with (directory/"rows.csv").open(encoding="utf-8",newline="") as f:
        reader=csv.reader(f)
        next(reader)
        data=_index(reader,rec["manifest"])
    return rec["run_id"],rec["manifest"],policy,rec["allocation"]["k"],data,rec["labels_sha256"]


def _align_memory(ids, right):
    """Build a comparison-only view. Preserve the manifest, hashes and original run."""
    rows = right.rows
    scores = rows.scores
    # Consuming each position once rejects duplicate keys on either side.
    positions = {key: i for i, key in enumerate(scores.ids)}
    if len(positions) != len(ids):
        raise AuditError("duplicate ID")
    try:
        order = tuple(map(positions.pop, ids))
    except KeyError:
        raise AuditError("ID mismatch") from None
    del positions

    def permute(values):
        return tuple(map(values.__getitem__, order))

    aligned = replace(scores, ids=ids, values=permute(scores.values),
                      groups=permute(scores.groups) if scores.groups else ())
    allocation = replace(rows.allocation, weights=permute(rows.allocation.weights))
    return replace(right, rows=replace(rows, scores=aligned, allocation=allocation,
                                       decisions=permute(rows.decisions)))


def _memory_changes(left, right):
    """Only for already validated in-memory runs with identical ordered IDs."""
    a, b = left.rows, right.rows
    ids = a.scores.ids
    va, vb = a.scores.values, b.scores.values
    da, db = a.decisions, b.decisions
    wa, wb = a.allocation.weights, b.allocation.weights
    labels = left.labels.values if left.labels is not None else None
    for j in sorted(range(len(ids)), key=ids.__getitem__):
        if va[j] == vb[j] and da[j] == db[j] and wa[j] == wb[j]:
            continue
        key = ids[j]
        y = labels[key] if labels is not None else None
        p, q = da[j], db[j]
        u, v = wa[j], wb[j]
        # Subtract the two original per-row contributions in their original order.
        fn = ((1-v) if y and not q else 0.0) - ((1-u) if y and not p else 0.0)
        fp = ((1-v) if not y and q else 0.0) - ((1-u) if not y and p else 0.0)
        yield key, va[j], vb[j], p, q, u, v, y, fn, fp


def _indexed_changes(a, b):
    for key in sorted(a):
        _,s0,p0,w0,y,f0,g0=a[key]
        _,s1,p1,w1,_,f1,g1=b[key]
        if s0!=s1 or p0!=p1 or w0!=w1:
            yield (key,s0,s1,p0,p1,w0,w1,y,
                   f1-f0 if y is not None else None,g1-g0 if y is not None else None)


def _emit(changes, result):
    """Collect ID summaries while streaming the optional CSV in sorted order."""
    for key,s0,s1,p0,p1,w0,w1,y,fn,fp in changes:
        event = ""
        if p0 != p1:
            result["changed_ids"].append(key)
            if y is not None:
                event = ("introduced_" if p1!=y else "resolved_") + ("fn" if y else "fp")
                result[event].append(key)
        if w0 != w1:
            result["weight_changed_ids"].append(key)
        yield (key,s0,s1,p0,p1,int(p0!=p1),event,w0,w1,w1-w0,
               fn if y is not None else None,fp if y is not None else None)


def compare(left, right, *, allow_changes=(), out=None) -> dict:
    """Align two compatible runs by ID and report only explicitly allowed contrasts."""
    allowed=field_set(allow_changes)
    if not (allowed <= {"scores",*EXPERIMENT} or allowed in ({"cutoff"},{"rule"},{"rate"})):
        raise AuditError("unsupported or mixed comparison")
    if allowed & EXPERIMENT and "scores" not in allowed:
        raise AuditError("model substitution must be a score experiment")
    if isinstance(left, Run) and isinstance(right, Run) and left.path is right.path is None:
        x,y = left.rows,right.rows
        ids = x.scores.ids
        n = len(ids)
        if not n or not all(ids):
            raise AuditError("invalid comparison keys")
        if left.labels is None:
            if len(set(ids)) != n:
                raise AuditError("invalid comparison keys")
        else:
            mapping = left.labels.values
            if not ordered_keys(ids, mapping) and (n != len(mapping) or set(ids) != mapping.keys()):
                raise AuditError("invalid comparison keys")
        for rows in (x,y):
            w = rows.allocation.weights
            if w is None:
                raise AuditError("insufficient candidates")
            if (len(rows.scores.ids)!=n or len(w)!=n or len(rows.decisions)!=n or len(rows.scores.values)!=n
                    or len(rows.scores.groups) not in (0,n)):
                raise AuditError("invalid comparison lengths")
        if ids != y.scores.ids:
            right = _align_memory(ids, right)
            y = right.rows
        evaluated = left.labels is not None
        if evaluated != (right.labels is not None) or (
                evaluated and left.labels.values != right.labels.values):
            raise AuditError("label mismatch")
        if x.scores.groups != y.scores.groups:
            raise AuditError("group mismatch")
        ida = idb = None
        ma,mb = x.scores.meta,y.scores.meta
        pa,pb = policy_dict(x),policy_dict(y)
        ka,kb = x.allocation.k,y.allocation.k
        ha,hb = (left.labels.digest,right.labels.digest) if evaluated else (None,None)
        score_changes = x.scores.values != y.scores.values
        row_changes = _memory_changes(left,right)
    else:
        ida,ma,pa,ka,a,ha=_open(left)
        idb,mb,pb,kb,b,hb=_open(right)
        if a.keys()!=b.keys():
            raise AuditError("ID mismatch")
        if any(a[i][4]!=b[i][4] for i in a):
            raise AuditError("label mismatch")
        if any(a[i][0]!=b[i][0] for i in a):
            raise AuditError("group mismatch")
        score_changes = any(a[i][1]!=b[i][1] for i in a)
        n, evaluated = len(a), next(iter(a.values()))[4] is not None
        row_changes = _indexed_changes(a,b)
    changes={k for k in ma if k not in ("scores_sha256","labels_sha256") and ma[k]!=mb[k]}
    if score_changes:
        changes.add("scores")
    for key in ("cutoff","rate"):
        if decimal(pa[key])!=decimal(pb[key]):
            changes.add(key)
    if pa["rule"]!=pb["rule"]:
        changes.add("rule")
    if not changes <= allowed:
        raise AuditError("undeclared or protected fields: "+",".join(sorted(changes-allowed)))
    if ka!=kb and "rate" not in allowed:
        raise AuditError("quota mismatch")
    if not (set(pa["allow_transfer"]) ^ set(pb["allow_transfer"])) <= (changes & EXPERIMENT):
        raise AuditError("transfer exceptions changed")
    for key in ("target_sensitivity","reason"):
        if pa[key]!=pb[key] and "cutoff" not in allowed:
            raise AuditError("selection differs: "+key)
    for key in ("comparison","ties","rounding","precision","schema_version",
                "source_manifest_sha256","source_labels_sha256"):
        if pa[key]!=pb[key]:
            raise AuditError("policy mismatch: "+key)

    result=dict(left=ida,right=idb,n=n,changed_fields=sorted(changes),
                allowed=sorted(allowed),changed_ids=[],weight_changed_ids=[],
                introduced_fn=[],resolved_fn=[],introduced_fp=[],resolved_fp=[],
                score_hash_equal=ma["scores_sha256"]==mb["scores_sha256"],
                label_hash_equal=ha==hb if ha is not None else None,
                evaluated=evaluated)
    table = _emit(row_changes,result)
    if out is None:
        for _ in table:
            pass
        result["decision_change_rate"]=len(result["changed_ids"])/n
    else:
        with stage(out,"comparison") as (temp, final):
            write_table(temp/"changes.csv",
                        "observation_id score_a score_b decision_a decision_b decision_changed error_event weight_a weight_b delta_weight delta_fn delta_fp".split(),table)
            result["decision_change_rate"]=len(result["changed_ids"])/n
            summary={k:len(v) if isinstance(v,list) and k not in ("allowed","changed_fields") else v
                     for k,v in result.items()}
            (temp/"summary.json").write_bytes(encode(summary))
        result["path"]=str(final)
    return result
