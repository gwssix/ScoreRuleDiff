# ScoreRuleDiff API and file formats

Use this reference with the [worked example](Usage.md). The package operates locally on saved binary scores. Inputs are comma-separated tables and a JSON manifest. No estimator object is required.

## Workflow

Import all functions in this guide from `scorerulediff`. File and directory arguments accept strings or `pathlib.Path` objects. Obtain the immutable input records through the functions below so that their validation and provenance stay intact. Audit summaries are dictionaries.

| Stage | Inputs | Return |
|---|---|---|
| `register` | Input folder and metadata | Path to the manifest |
| `load_scores`, `load_labels` | Input folder | `Scores` or `Labels` |
| `freeze` | Labeled validation folder and a sensitivity goal, or a fixed cutoff with a reason | `Policy` |
| `apply` | Target `Scores`, policy and optional withholding specification | `Rows` with decisions and an allocation |
| `evaluate` | Rows and optional target labels | `Run` with metrics when labels are present |
| `replay` | Saved run and the corresponding original input folders | Dictionary of checks and a validation file path |
| `compare` | Two compatible runs and an explicit list of permitted changes | Dictionary of differences by observation |
| [`contrast_bounds`](Contrast.md) | Two runs differing only by withholding rule | Aggregate error count differences under shared ranks |

## Input contract

Each input folder represents one model output on one split. Use nonempty UTF-8 CSV files with a single header row. Header order is flexible. Supply exactly the columns shown, with `group_id` optional. Each row must have the same width as its header.

| File | Column | Contract |
|---|---|---|
| `scores.csv` | `observation_id` | Unique string key for one observation. Preserve leading zeros. |
| `scores.csv` | `score` | Finite numeric value interpreted on the declared scale and precision. |
| `scores.csv` | `group_id` | Optional repeated-observation key. A group may occur on multiple rows. |
| `labels.csv` | `observation_id` | Unique string key. Evaluation requires the exact set of score keys in any order. |
| `labels.csv` | `y_true` | Literal `0` or `1`. The positive class is `1`. |

Keys must be nonempty, with no surrounding whitespace or null characters. Target labels belong in their own file. Keep the same observation key for a row across revisions. Group keys support overlap checks and identity checks. Counts and budgets always operate on rows.

### Registration

`register(directory, metadata, *, labeled=True) -> Path`

Supply exactly the following 13 fields in a dictionary. Every value must be a nonempty string without surrounding whitespace, including the fold and seed.

| Field | Meaning or allowed values |
|---|---|
| `task` | Binary prediction task |
| `cohort` | Population identifier and scope of the overlap check |
| `unit` | Meaning of one observation |
| `positive_definition` | Meaning of a label of 1 |
| `window` | Applicable time horizon or observation window |
| `split` | `validation` for threshold selection, `test` or `external` for application |
| `model` | Scoring model identifier |
| `checkpoint` | Version or digest of the model state |
| `fold` | Model fold |
| `seed` | Model seed |
| `scale` | `probability` in [0, 1], `logit` or `real` |
| `transform` | Transformation already applied to the scores |
| `precision` | `decimal` or `binary64` |

Registration hashes the exact bytes of `scores.csv` and, by default, `labels.csv`. For a score-only target use `labeled=False`. It writes `manifest.json` with the supplied fields, `schema_version` set to `"1"`, `scores_sha256` and, if labeled, `labels_sha256`. An identical manifest can be reused. A different existing manifest raises `FileExistsError`. Use a new directory for a revision.

`load_scores(directory) -> Scores` validates the manifest, checks score bytes, parses the table and returns `ids`, `values`, `groups`, `meta` and `manifest_hash`. The tuple `groups` is empty when the column is absent. The loader never opens the target label table.

`load_labels(directory) -> Labels` parses the labels and returns a key-to-label mapping in `values` and a byte digest in `digest`. The label key set and any registered label digest are checked upon alignment in threshold selection or evaluation. Use labeled registration when labels are available at ingestion. For later labels on a score-only registration, the run records the supplied digest when evaluated with labels.

### Numbers and ties

Numeric parameters accept decimal strings, integers, floats or `Decimal` values. Prefer strings when the written decimal value matters. Use a period as the decimal separator. Numeric tokens must fit the supported precision and range. Binary floating-point conversion rejects overflow and conversion of a nonzero value to zero.

`decimal` preserves the supplied decimal scores. `binary64` uses Python floating-point values. The comparison is exact within the chosen representation. `Closest` compares distances in that representation. Near-equality does not create a tie. Withholding weights and expected error contributions use floating-point arithmetic in both modes.

## 1. Select a threshold

`freeze(source=None, *, target_sensitivity=None, cutoff=None, reason="") -> Policy`

Choose one mode.

- **Validation.** Use a labeled `validation` directory and a goal in [0, 1]. With P positive examples, the cutoff is the score of the `ceil(goal × P)`-th highest positive example. For a zero goal the maximum observed score is used. At least one positive is required in either case. This gives the highest observed cutoff meeting the goal on the source.
- **Manual.** Pass `cutoff` and a nonblank `reason`. Omit `source` and `target_sensitivity`. The target scale and precision are applied when the policy is used.

The policy retains the cutoff, selection reason and, where applicable, the source registration and sensitivity goal. The selected threshold carries no target sensitivity guarantee.

## 2. Apply the policy

`apply(target, policy, *, withholding=None, allow_transfer=()) -> Rows`

Pass a `Scores` object from the target split. A decision equals 1 when `score >= cutoff`. `Rows.decisions` and `Rows.allocation.weights` follow the score table's row order. Keep the original `Rows.scores.ids` alongside these arrays. Withholding is a separate calculation from the binary decision.

For source-based policies the task, unit, window, model, checkpoint, fold, seed, scale, transform and precision must match. For an intentional model-state substitution, `allow_transfer` must name exactly the differing fields among `checkpoint`, `fold` and `seed`. A manual policy accepts no transfer exception.

Within one cohort, source and target observation IDs and any supplied group IDs must be disjoint. The positive definition must match. Across cohorts, check for overlap independently and assess whether the positive definitions are comparable. Missing group keys limit overlap detection.

### Withholding and boundaries

Omit `withholding` to retain every row. Otherwise pass a two-element tuple such as `("Closest", "0.20")`. The rule names are case sensitive. For N rows and a rate r in [0, 1], the requested integer count is `k = floor(r × N + 0.5)`.

| Rule | Priority |
|---|---|
| `Random` | Equal expected weight k/N for every observation. No random sample is drawn. |
| `Closest` | Smallest absolute distance from the cutoff first |
| `Highest` | Highest score first |
| `Highest-below` | Highest score among those strictly below the cutoff first |

`Rows.allocation` exposes `rule`, `rate`, `k`, `candidates`, `strict`, `m`, `d` and `weights`. For ranked rules, `strict` counts rows ahead of the boundary. At the boundary, `d` slots remain for `m` equal priorities. Each receives weight d/m. Earlier rows receive 1 and later rows receive 0. When d equals m the entire boundary is withheld. For a partial random budget the entire table forms the boundary.

If `Highest-below` has fewer than k candidates, `weights` is `None`. Inspect `candidates` and `k`, report the shortage and avoid comparing this run. The requested budget is preserved.

## 3. Evaluate and save

`evaluate(rows, labels=None, *, out=None, reference=None) -> Run`

Supply target labels only here. Without labels, `run.metrics` is empty. With labels, each entry in `run.metrics` has `numerator`, `denominator`, `value`, `unit` and `status`. Read `status` before using `value`. The possible statuses are `ok`, `zero_denominator` and `insufficient_candidates`. An unavailable value is `None`. Counts use denominator 1.

| Keys | Calculation |
|---|---|
| `n`, `p`, `k` | Original row count N, positive count P and requested budget k |
| `tp`, `tn`, `fn`, `fp` | Counts from binary decisions before withholding |
| `remaining_fn`, `remaining_fp` | Sum of 1 minus the withholding weight over each type of error |
| `fn_min`, `fn_max`, `fp_min`, `fp_max` | Extremes over admissible boundary selections, separately for each error type |
| `mpr` | Expected remaining false negatives / P |
| `wpf` | Sum of positive rows' withholding weights / P |
| `fp_per_1000` | 1,000 × expected remaining false positives / N |
| `coverage` | (N − k) / N for a feasible allocation |

For a partial boundary, let E denote errors left after the strict choices and t the errors among the m tied rows. The minimum is `E - min(d, t)`, the expectation is `E - d × t/m` and the maximum is `E - max(0, d - (m - t))`. These are selection bounds. They imply neither statistical confidence nor simultaneous attainability of the two minima. Outcomes after a withheld case is reviewed are outside the calculation.

Without `out`, `run.path` is `None`. With an output parent directory, a fresh `run-*` folder is created and its path returned in `run.path`. An optional nonblank `reference` records a related run identifier.

| Saved file | Contents |
|---|---|
| `record.json` | Run ID, versions, manifest, digests, allocation summary and optional reference |
| `policy.json` | Cutoff, comparison operator, reason, source information, transfer exceptions, rule, rounding and tie policy |
| `rows.csv` | IDs, scores, decisions, weights, partial-boundary flags, labels and error contributions where available |
| `metrics.csv` | One row per metric, including status, k and coverage. Present only for labeled runs. |

## 4. Replay a saved run

`replay(record, *, inputs, source=None, out=None) -> dict`

Pass the saved run directory or its `record.json` and the target input directory. For a validation-based policy, pass the original `source` directory. For a manual policy omit it.

The check visits `record`, `target`, `policy`, `source`, `saved_results` and `recalculation` in sequence. Recalculation uses the registered policy and inputs and checks regenerated artifacts. Preserve the run directory name, package version, schema version and exact input bytes, including line endings and row order.

Read `status`, `steps` and `reason`. A failed check marks the first failing stage `FAIL` and subsequent stages `NOT VERIFIED`. A manual policy leaves the inapplicable source stage `NOT VERIFIED` with `source_required=False` and can still pass overall. The returned `path` points to `validation.json` in a fresh `check-*` directory under `out` or, by default, the parent of the saved run.

## 5. Compare compatible runs

`compare(left, right, *, allow_changes=(), out=None) -> dict`

Each side may be a `Run`, saved directory or `record.json` path. Saved runs are read from disk with artifact checks. The comparison aligns observations by key. It requires equal ID sets and group assignments. Both sides must have matching labels by ID or both must be unlabeled.

| Allowed change | Intended comparison |
|---|---|
| `()` | Same analysis, including a change of physical row order |
| `("rule",)` | Different rules with the same scores, cutoff, rate and budget |
| `("rate",)` | Different budgets for a fixed rule |
| `("cutoff",)` | Different thresholds with the same source registration, or two manual policies |
| `("scores",)` | Replacement scores on the same observation set. Add any changed `fold`, `seed` or `checkpoint` names when required. |

Use only one row of this table per comparison. For a source-based replacement, declare any model-state differences at application time too. Target cohort, task, model family, precision, transformation and other protected fields stay fixed. Comparing separate cohorts requires separate summaries.

- `score_hash_equal` and `label_hash_equal` describe file bytes. A comparison can find no decision changes despite a hash mismatch. `label_hash_equal` is `None` for unlabeled runs.
- `changed_fields` reports detected field changes. `changed_ids` contains binary transitions. `decision_change_rate` divides their count by N. `weight_changed_ids` identifies changes to withholding weights.
- `introduced_fn`, `resolved_fn`, `introduced_fp` and `resolved_fp` describe binary error events from left to right. They require labels. Check `evaluated` before interpreting empty event lists.
- With `out`, the result's `path` is a new `comparison-*` directory. `summary.json` reports counts in place of ID lists. `changes.csv` includes rows whose score, decision or weight changed. Its `delta_weight`, `delta_fn` and `delta_fp` use right minus left. The last two measure changes in residual contributions and can differ from binary event counts.

## Rule contrasts in the enhanced source

```python
contrast_bounds(left, right, *, metric="remaining_fp", coupling="shared_rank", out=None)
```

For a `Run`, a run folder or a `record.json` path on each side, calculate the right-minus-left change in one remaining error count. Use `metric="remaining_fn"` for false negatives. Read `status` and `reason` before using `bounds` or `probability`. With `out`, the same dictionary is written to `<out>/<contrast_id>/contrast.json`. See [matching requirements, result fields and examples](Contrast.md). This function was added in 1.1.0.

## Failures and data handling

Contract violations generally raise `AuditError`, a subclass of `ValueError`. Missing files and write failures may raise `OSError`. Replay reports most validation and input read failures through its returned status. The output location must still be writable.

Store inputs, outputs and original records in a trusted location. Hash checks depend on the integrity of the reference record. The run directory can contain individual scores, labels and identifiers. Review outputs before sharing and retain only the artifacts appropriate for the intended audience.

## Record integrity and exceptions

Pass a collection or iterator of field names for either permission list. For a single field use a singleton tuple such as `("fold",)`. Bare strings and unhashable entries are rejected. A saved allocation requires integer counts and a boolean availability flag. Replay checks the complete manifest field set against the actual inputs. A later label file is permitted if the score-only registration predates label availability. Its digest is recorded on evaluation.

Comparison checks saved artifacts and the compatibility of the selected contrast. Use replay with the original input snapshots to verify provenance before comparing two runs. For common failures see [recovery steps](Troubleshooting.md).

## Precision and boundary audit

The budget is the nearest integer to N times the requested decimal rate, with half units rounded up. Always report k and the achieved coverage. The realized rate can exceed the request. At N=5 and rate=0.50 the quota is 3.

Closest compares distances after subtraction in the declared representation. Decimal mode uses a 4096-digit local context within the accepted input range. Binary64 uses the rounded binary subtraction. With cutoff 0.5 the printed scores 0.3 and 0.7 tie in decimal mode. In binary64, 0.7 has the smaller computed distance. The pair 0.4 and 0.6 ties in both modes. No display rounding or tolerance is used to manufacture ties. Split-boundary weights are marginal inclusion probabilities. A minimum and maximum refer to one error type at a time and carry no probability of reversal without specifying a sampling law. Candidate shortages are excluded with an explicit status.
