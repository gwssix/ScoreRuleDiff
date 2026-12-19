# Decision and allocation rules

For a requested fraction `r` and `N` observations, the slot count is `floor(r × N + 0.5)`. Coverage is `1 − k/N`. Scores at the cutoff are positive.

| Rule | Priority |
| --- | --- |
| Random | All rows share the same weight `k/N` |
| Closest | Increasing distance to the cutoff |
| Highest | Decreasing score |
| Highest-below | Decreasing score among scores strictly below the cutoff |

If only `d` slots remain for `m` tied rows, each receives weight `d/m`. An error contributes `1 − weight` to the expected remaining error count. A partial boundary yields separate attainable bounds for false negatives and false positives. Their extrema can require different assignments.

When comparing rules under [one shared random order](Contrast.md), subtracting marginal bounds yields outer limits. The enhanced calculation uses the common rows and their error count to determine which endpoints can occur together.

A shortage under Highest-below has its own status. Reducing the slot count would change the comparison. See the [example](Usage.md) and [design principles](design-docs/core-beliefs.md).
