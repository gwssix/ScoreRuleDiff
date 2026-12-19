# Design principles

1. **Separate selection from evaluation.** The target decision path has no argument for target labels.
2. **Make comparisons explicit.** Match rows by key and declare which property may change. Preserve the original population in error denominators.
3. **Represent uncertainty at the boundary.** Preserve exact priorities under the registered score representation. Avoid deciding ties by input order.
4. **Keep a reference independent.** Use hand calculations or explicit subset enumeration for expected results. A changed implementation cannot serve as its own reference.
5. **State the coupling.** A [rule contrast](../Contrast.md) uses one uniform order of observations. Keep equal counts separate from strict reversals and report any unsupported probability explicitly.

See [verification criteria](../QUALITY_SCORE.md).
