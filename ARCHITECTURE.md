# Architecture

The package accepts registered, local score tables. Each directory describes a single model output on a single split. Stable observation keys connect decisions to optional outcomes and to later comparisons.

```mermaid
flowchart TD
    A["Validation scores and labels"] --> B["freeze"]
    M["Manual cutoff and reason"] --> B
    B --> C["apply"]
    D["Target scores"] --> C
    C --> E["evaluate"]
    F["Optional target labels"] --> E
    E --> G["Run record and result files"]
    G --> H["replay"]
    I["Original inputs"] --> H
    G --> J["compare"]
    K["Second compatible run"] --> J
```

## Module boundaries

| Module | Responsibility |
| --- | --- |
| [core](src/decision_policy_audit/core.py) | Immutable records, version constants and validation errors |
| [validation](src/decision_policy_audit/validation.py) | Table parsing, registration, digests and key alignment |
| [threshold](src/decision_policy_audit/threshold.py) | Threshold selection, transfer checks and target decisions |
| [withholding](src/decision_policy_audit/withholding.py) | Slot counts, ranking and fractional tie allocation |
| [metrics](src/decision_policy_audit/metrics.py) | Outcome join, denominators and marginal bounds |
| [storage](src/decision_policy_audit/storage.py) | Staging, file writes and saved artifacts |
| [replay](src/decision_policy_audit/replay.py) | Verify a record against trusted inputs and recompute |
| [comparison](src/decision_policy_audit/comparison.py) | Compare compatible runs by identifier and permitted change |

The [public import surface](src/decision_policy_audit/__init__.py) exposes score loading and registration alongside the five audit operations. The [API reference](docs/API.md) defines the exact input contracts. Only the validation split supplies outcomes for threshold selection. Target outcomes first enter the calculation at evaluation.
