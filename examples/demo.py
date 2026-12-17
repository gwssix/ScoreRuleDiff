"""Run after installation with python -m examples.demo."""
from pathlib import Path
from decision_policy_audit import apply, compare, evaluate, freeze, load_labels, load_scores, replay
from decision_policy_audit.storage import stage
from .fixtures import write, S2
from .week1 import check


def run(out):
    with stage(out,"demo") as (d,final):
        source=write(d/"source", split="validation",
                     ids=("V1", "V2", "V3", "V4"),
                     values=("0.45", "0.55", "0.80", "0.20"))
        target=write(d/"target")
        alternative=write(d/"replacement",values=S2)
        policy=freeze(source,target_sensitivity=".90")
        if str(policy.cutoff) != "0.45":
            raise AssertionError("validation cutoff mismatch")
        transfer=apply(load_scores(target),policy)
        registered=evaluate(transfer,load_labels(target),out=d)
        validation=replay(registered.path,inputs=target,source=source,out=d)
        if validation["status"]!="PASS":
            raise AssertionError("source transfer replay")
        fixed=freeze(cutoff="0.5",reason="example A")
        a=evaluate(apply(load_scores(target),fixed),load_labels(target),out=d)
        b=evaluate(apply(load_scores(alternative),fixed),load_labels(alternative),
                   out=d,reference=a.path.name)
        result=compare(a,b,allow_changes=["scores"],out=d)
        if result["changed_ids"]!=["A","C"]:
            raise AssertionError("wrong observations")
        check(d)
    return final


if __name__=="__main__":
    print("Synthetic A and B passed:",run(Path("runs")))
