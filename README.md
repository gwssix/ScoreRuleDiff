# ScoreRuleDiff

Trace which binary decisions changed between two sets of saved scores. Recompute a recorded run, compare decisions by observation ID and measure how a fixed withholding budget affects remaining errors.

**Version 1.1.0** · Python 3.11 or later · [MIT License](LICENSE.txt)

[Compare withholding rules](docs/Contrast.md) with `contrast_bounds`. The [original release](https://doi.org/10.5281/zenodo.25366107) remains available for strict replay of its own records.

## Reproduce the results

Extract the complete source archive into a writable directory. From that directory, run the command below with CPython 3.11. It verifies the package files and runs the decision swap, tied allocation, paired probabilities and saved-run checks. No installation, network or patient data is required.

```text
python -I -B -S support/reproduce.py
```

Expect changed synthetic IDs A and C, and sign counts 12, 84 and 24 over 120 shared orders. See the [reproduction guide](support/README.md) for the full score grid, archived-release check, public data instructions, benchmark summaries and figure scripts.

## Try the four-row audit

Use Python 3.11 or later in a writable directory. These examples use the standard library and synthetic data. No package download or model file is needed. From the repository root in a fresh Windows CMD session, run

```bat
set "PYTHONPATH=%CD%\src"
python -B examples\quickstart.py
```

On Linux or macOS, use `export PYTHONPATH="$PWD/src"` and `python3 -B examples/quickstart.py`. The reference checks were run on Windows.

```text
cutoff=0.50 k=1 remaining_fn=0.5 remaining_fp=0.5
replay=PASS reorder_changes=0 swap_changes=2
```

The validation cutoff is 0.50. Two errors tie for a single slot, so each contributes half an expected error. Reversing the file changes its digest. Comparing the reordered rows by ID still finds zero changes. Swapping two scores moves a false negative to a different observation while keeping all error totals fixed.

[Work through the arithmetic](docs/Usage.md) · [Look up inputs and outputs](docs/API.md) · [Diagnose a failure](docs/Troubleshooting.md)

## Compare two rules under a shared order

With the same `PYTHONPATH`, run the [five-row example](examples/contrast_demo.py) from this source root.

```bat
python -B -m examples.contrast_demo
```

```text
Random - Highest | remaining_fp | n=5 k=1
min=-1 mean=0.1 max=1
lt=0.1 eq=0.7 gt=0.2 reversal=0.1
```

The mean favours Highest. Random leaves strictly fewer false positives in 10% of the shared orders. The [guide](docs/Contrast.md) explains attainable limits, ties, unavailable probabilities and the assumptions behind this calculation.

## Choose an operation

| Goal | Call | Result |
| --- | --- | --- |
| Set the cutoff from validation labels or a specified value | `freeze` | Policy with selection details |
| Make decisions using target scores alone | `apply` | Binary calls and withholding weights |
| Measure residual errors when labels exist | `evaluate` | Saved run, denominators and error bounds |
| Verify the original bytes and recompute a run | `replay` | Per-stage verification results |
| Trace changes between compatible runs | `compare` | Changed decisions, weights and error contributions by ID |
| Bound a change in residual FN or FP counts | `contrast_bounds` | Right-minus-left extrema, mean and sign probabilities |

Use `scores.csv` with string keys and finite scores. Supply `group_id` for repeated observations. Keep binary outcomes in a separate `labels.csv`. Register each version with its task, split, precision and model information before use.

## Run the source checks

Continue in the same CMD session. The checks use synthetic rows.

For the rule contrast tests alone, run

```bat
python -B -m unittest tests.test_contrast tests.test_contrast_validation tests.test_contrast_math
```

The original audit and enumeration commands follow.

```bat
python -B examples\verify_install.py
python -B -m examples.policies
python -B -m examples.demo
python -B -m benchmarks.exhaustive
```

- The verifier exercises 40 checks on the imported package. The policies example ends with `Candidate shortage detected` after checking an infeasible budget.
- The demo creates a fresh directory under `runs/`. Inspect its input, recorded policy, rows and comparison together.
- The exhaustive check enumerates 200,000 four-row cases. Its expected totals are 176,000 feasible cases, 24,000 expected refusals and zero mismatches.

## Install from a local copy

For the distribution metadata tests, use a fresh virtual environment and install this source tree. The build uses setuptools 80.9 or newer. Pip may need access to a package index to obtain build dependencies. From the repository root in a new Windows CMD session, run

```bat
set "PYTHONPATH="
python -m venv .venv
.venv\Scripts\python -m pip install .
.venv\Scripts\python -I -B examples\verify_install.py
.venv\Scripts\python -B -m unittest discover -s tests -t . -v
```

## Scope and privacy

This is a local research tool. It works from scores and does not train models or determine patient care. Bounds reflect possible tie allocations. They do not estimate outcomes after human review. Keep real inputs, manifests, records and comparison outputs outside the repository. Use synthetic data when reporting errors.

[Architecture](ARCHITECTURE.md) · [Verification scope](docs/QUALITY_SCORE.md) · [Data handling](docs/SECURITY.md) · [Changes](CHANGELOG.md)

## Development

Dayoung Ryu led the design and development of the original ScoreRuleDiff release. AI was used for debugging. Version 1.1.0 used OpenAI Codex for implementation, tests, reproducibility checks and documentation.

## License

Copyright (c) 2026 Dayoung Ryu

The [MIT License](LICENSE.txt) covers the original ScoreRuleDiff source code, documentation, synthetic examples and fixtures, tests, and benchmark code included in this repository. You may use, modify, redistribute, and sell the software. Retain the copyright and permission notices in all copies or substantial portions of the software.

Third-party materials remain subject to their own terms. This license does not cover the underlying research datasets, patient-level or derived research records, manuscripts, or publication figures and tables.
