# Changelog

## 1.0.0

First public version of ScoreRuleDiff. The decision rules and file schemas are unchanged from the internal 0.1.0 implementation.

- Freeze a cutoff from a validation sensitivity target or record a manual threshold.
- Apply four fixed-budget rules to binary scores. Report unmet budgets and bound residual errors when a tie crosses the selection boundary.
- Save and replay runs with versioned manifests and compare aligned observations.
- Include a worked four-row example, a hand-calculated reference and an exhaustive synthetic check.

Schema version 1 applies to this version. Strict replay requires matching package versions and original files. Keep the original installation for earlier records. To compare versions, generate fresh runs on the same inputs.
