# ScoreRuleDiff

Trace which binary decisions changed between two sets of saved scores. Recompute a recorded run, compare decisions by observation ID and measure how a fixed withholding budget affects remaining errors.

**Version 1.0.0** · Python 3.11 or later · [MIT License](LICENSE.txt)

The public Python API described in [docs/API.md](docs/API.md) is the compatibility baseline for version 1.0.0. Strict replay requires the same software version and original inputs. Keep the original environment for earlier records.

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

## Choose an operation

| Goal | Call | Result |
| --- | --- | --- |
| Set the cutoff from validation labels or a specified value | `freeze` | Policy with selection details |
| Make decisions using target scores alone | `apply` | Binary calls and withholding weights |
| Measure residual errors when labels exist | `evaluate` | Saved run, denominators and error bounds |
| Verify the original bytes and recompute a run | `replay` | Per-stage verification results |
| Trace changes between compatible runs | `compare` | Changed decisions, weights and error contributions by ID |

Use `scores.csv` with string keys and finite scores. Supply `group_id` for repeated observations. Keep binary outcomes in a separate `labels.csv`. Register each version with its task, split, precision and model information before use.

## Run the source checks

Continue in the same CMD session. The checks use synthetic rows.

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

Dayoung Ryu led the design and development of ScoreRuleDiff. AI was used for debugging.

## License

Copyright (c) 2026 Dayoung Ryu

The [MIT License](LICENSE.txt) covers the original ScoreRuleDiff source code, documentation, synthetic examples and fixtures, tests, and benchmark code included in this repository. You may use, modify, redistribute, and sell the software. Retain the copyright and permission notices in all copies or substantial portions of the software.

Third-party materials remain subject to their own terms. This license does not cover the underlying research datasets, patient-level or derived research records, manuscripts, or publication figures and tables.
