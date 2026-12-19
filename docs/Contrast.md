# Comparing two withholding rules

Version 1.1.0 adds one public function. The original published 1.0.0 source does not contain it. Record the source digest alongside the version.

```python
from scorerulediff import contrast_bounds

result = contrast_bounds(left, right, metric="remaining_fp", coupling="shared_rank", out=None)
```

Only `left` and `right` are positional. Both must represent the same observations evaluated under the same fixed policy, apart from the withholding rule. The result concerns one **count** at a time. Define Δ as the residual count on the **right minus the left**. A negative value means fewer errors on the right.

## Five-row example

Run [the complete example](../examples/contrast_demo.py) from the source root using the [README instructions](../README.md). It registers synthetic scores, applies both policies before loading labels, saves and replays both runs, reads back the contrast and checks the reverse direction.

| Row | Score | Label | Base error |
| --- | ---: | ---: | --- |
| 01 | 0.9 | 0 | FP |
| 1 | 0.9 | 1 | None |
| 3 | 0.8 | 0 | FP |
| 4 | 0.1 | 0 | None |
| 5 | 0.1 | 0 | None |

With cutoff 0.50 and rate 0.20 there is one slot. Highest takes the first ranked of rows 01 and 1. Random takes the first ranked of all five. The two selections use the **same** random ordering of the five rows. Highest leaves 1.5 FPs on average and Random leaves 1.6.

```python
result = contrast_bounds(highest, random, out="runs")
if result["status"] == "ok":
    print(result["bounds"]["mean"], result["probability"]["reversal"])
```

Over all 120 equally likely orders, Random leaves fewer, equal or more FPs in 12, 84 and 24 orders respectively. Thus Δ ranges from -1 to 1, its mean is 0.1 and the strict reversal probability is 0.1. Swapping the inputs negates the mean and exchanges the negative and positive masses. The reversal probability remains 0.1.

## Input contract

- Each argument accepts an evaluated `Run`, a run directory or its `record.json`. A `Run` with a path is read from disk. A memory-only run has a null run ID. The two input forms can be mixed.
- Use `remaining_fp` (default) or `remaining_fn`. The only supported coupling is `shared_rank`. Choose among Random, Closest, Highest and Highest-below. The no-withholding rule can enter a zero-rate contrast. A self-comparison is valid.
- The API validates both runs and aligns **all** rows by exact observation ID. File order may change. Scores in the registered representation, base decisions, group assignments, labels and protected target metadata must agree. Two unlabeled runs can be checked for compatibility. One labeled and one unlabeled run cannot be paired.
- Both runs must match on cutoff, comparison, selection reason, source registration, sensitivity target, transfer permissions, rounding, ties, numerical rate and integer quota. A shared quota alone is insufficient. Use [compare](API.md) to trace changed observations, replacement scores or a new cutoff.
- Saved records, policies, table headers, digests, decisions, allocations, contributions and metrics are checked against the reconstructed target calculation. An in-memory source-based cutoff must also occur in the validation scores. The original validation labels are needed to verify threshold selection. **Replay both saved runs against trusted original inputs** for provenance. Preserve the source, environment, run and contrast digests separately.

## Reading the result

The [contrast-1 schema](../src/scorerulediff/schemas/contrast.schema.json) specifies the JSON fields. Read `status` before accessing nested values. Invalid inputs are rejected before checking for unavailable statistics.

| Status | Reason | Interpretation |
| --- | --- | --- |
| `insufficient_candidates` | `insufficient_candidates` | Highest-below has fewer than k eligible rows. Candidate counts and availability remain available. |
| `labels_absent` | `labels_absent` | Neither run has labels. As in a shortage, boundaries, intersection, bounds and probabilities are null. |
| `probability_limit` | `state_limit`, `frontier_limit` or `work_limit` | The exact extrema and mean calculation succeeded. The entire probability object is null. |
| `ok` | `expected_tie` | Mean Δ is exactly zero. All three masses are reported. Reversal is null because there is no expected ordering. |
| `ok` | `complete` | All quantities are available, including a strict reversal probability. |

`left` and `right` report the rule, run ID, candidate count, availability and normalized boundary. For each error type, E counts the errors remaining after definite selections, m is the size of the partially selected tie, d is the number of its selected slots and t is its error count. When there is no partial tie, m, d and t are zero. `intersection` reports m and t for rows common to both partial ties. The emitted rate is the requested decimal rate. The achieved withholding fraction is k/n.

`bounds.min` and `bounds.max` are attainable under the shared order. The outer limits `outer_min` and `outer_max` subtract separate marginal extrema. Read the two `*_attained` flags to see which outer endpoints are possible. A self-comparison of a variable tie can have wide outer limits and actual limits [0, 0]. `both_signs` requires a strictly negative and a strictly positive attainable difference.

`probability.lt`, `eq` and `gt` are the masses below, at and above zero. If mean Δ is positive, `reversal` equals `lt`. If negative, it equals `gt`. A tie never counts as a reversal. The mean and non-null probabilities are decimal **strings** rounded once to 34 significant digits with ties to even. Use `decimal.Decimal` to parse them. An individual value can round to `"1"` while the opposite tail remains positive. Read the tail directly.

## Calculation and limits

The observation set and all base errors are fixed. One uniform random order of observations breaks every priority tie on both sides. A group ID is an alignment constraint. Sampling is at the observation level. These are conditional allocation probabilities. They provide no sampling confidence interval, clinical effect estimate or forecast of post-review outcomes. FN and FP endpoints are separate and need not be attainable together.

For each rule the number X of selected boundary errors has a hypergeometric law with population m, t errors and d draws. Residual errors equal E - X and their expectation is E - d t / m, or E for an empty boundary. With overlap, partition the boundaries into left-only, right-only and common rows. If the two rules take x and y common rows, their common prefixes cancel through min(x,y). Only the next |x-y| common positions affect Δ. The remaining counts follow conditional hypergeometric laws. Their conditional extrema are piecewise linear in x and y. The implementation checks all corners and intersections of the relevant break lines.

| Method | Calculation |
| --- | --- |
| `none` | No error statistics are available. |
| `fixed` | One attainable value, possibly nonzero. |
| `one_sided` | All attainable differences have the same strict sign. |
| `single` | One varying marginal count. |
| `disjoint` | Two independent restrictions of one uniform order, combined by integer weight sums. |
| `shared` | Joint common-prefix probabilities, then conditional error counts. Identical or nested boundaries use the corresponding reduced law. |

For partial overlap, the algorithm tracks how many left-only, right-only and shared rows have appeared. It stops each path when either quota is filled and draws any remaining slots conditionally. Integer weights and exact fractions preserve small tails. The per-call ceilings are 250,000 visited states, 50,000 live states across the two layers and retained prefix pairs, and 5,000,000 charged transitions, weight terms and cumulative lookups. These limits bound counted operations. They give no guarantee about elapsed time or bytes of memory. When a limit prevents completion, partial probabilities are discarded. No simulation or independent-rank approximation is substituted.

## Output and failures

With `out=None` the function writes nothing. With a parent directory it verifies and publishes a fresh `<out>/<contrast_id>/contrast.json` and returns the same dictionary. Retrieve the file using `result["contrast_id"]`. The result contains aggregates and run references. It omits row IDs, individual scores, labels and local paths. Keep linkage information private.

A malformed or incompatible input raises `AuditError`. A file access or write failure raises `OSError`. Failed arithmetic checks raise `ArithmeticError` and resource failures such as `MemoryError` propagate. Only the explicit calculation ceilings produce `probability_limit`. A failed write leaves previous successful results intact.
