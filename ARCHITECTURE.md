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
    G --> L["contrast_bounds"]
    K --> L
    L --> N["Aggregate contrast and optional contrast.json"]
```

## Module boundaries

| Module | Responsibility |
| --- | --- |
| [core](src/scorerulediff/core.py) | Immutable records, version constants and validation errors |
| [validation](src/scorerulediff/validation.py) | Table parsing, registration, digests and key alignment |
| [threshold](src/scorerulediff/threshold.py) | Threshold selection, transfer checks and target decisions |
| [withholding](src/scorerulediff/withholding.py) | Slot counts, ranking and fractional tie allocation |
| [metrics](src/scorerulediff/metrics.py) | Outcome join, denominators and marginal bounds |
| [storage](src/scorerulediff/storage.py) | Staging, file writes and saved artifacts |
| [replay](src/scorerulediff/replay.py) | Verify a record against trusted inputs and recompute |
| [comparison](src/scorerulediff/comparison.py) | Compare compatible runs by identifier and permitted change |
| [contrast](src/scorerulediff/contrast.py) | Validate options, serialize conditional results and publish atomically |
| [contrast input](src/scorerulediff/_contrast_input.py) | Reconstruct runs, align full observations and require rule-only changes |
| [contrast bounds](src/scorerulediff/_contrast_bounds.py) | Count overlapping boundaries and calculate attainable extrema |
| [contrast probability](src/scorerulediff/_contrast_probability.py) | Combine shared prefixes and conditional draws using exact fractions |

The [public import surface](src/scorerulediff/__init__.py) exposes score loading and registration alongside the audit operations. The [API reference](docs/API.md) defines the exact input contracts. Only the validation split supplies outcomes for threshold selection. Target outcomes first enter the calculation at evaluation.

The enhanced [rule contrast](docs/Contrast.md) consumes two evaluated runs. Selection is reconstructed from scores before outcome checks. Its mathematical modules operate on counts only. The original run format and replay procedure remain unchanged.
