"""Persist four policies and compare them with a hand-calculated reference."""
import json
from pathlib import Path
from decision_policy_audit import apply,evaluate,freeze,load_labels,load_scores
from decision_policy_audit.storage import stage,write_table
from .fixtures import write


def check(out):
    expected=json.loads(Path(__file__).with_name("expected.json").read_bytes())["B"]
    with stage(out,"week1") as (temp, final):
        d=write(temp/"inputs")
        policy=freeze(cutoff="0.50",reason="synthetic example B")
        result=[]
        for rule, ref in expected["policies"].items():
            rows=apply(load_scores(d),policy,withholding=(rule,"0.25"))
            run=evaluate(rows,load_labels(d),out=temp)
            for name,target in [("remaining_fn",ref["fn"][1]),("remaining_fp",ref["fp"][1]),
                                ("mpr",ref["mpr"]),("fp_per_1000",ref["fp_per_1000"]),
                                ("wpf",ref["wpf"]),("coverage",expected["coverage"])]:
                v=run.metrics[name]
                error=abs(v.value-target)
                result.append((run.path.name,rule,name,target,v.numerator,v.denominator,v.value,error,
                               "PASS" if error<=1e-12 else "FAIL"))
        write_table(temp/"check.csv","run rule metric expected numerator denominator actual abs_error status".split(),result)
    if any(x[-1]!="PASS" for x in result):
        raise AssertionError("example B mismatch")
    return final


if __name__=="__main__":
    print(check("runs"))
