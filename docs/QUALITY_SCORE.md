# Verification matrix

| Layer | Acceptance criterion | Evidence to reproduce |
| --- | --- | --- |
| Decision logic | Exact calls at the cutoff and stable string keys | [Threshold](../tests/test_threshold.py) and [input](../tests/test_input.py) checks |
| Four-row allocation | 176,000 feasible settings, 24,000 expected refusals, zero mismatches | [Independent enumerator](../benchmarks/oracle.py) and [comparison driver](../benchmarks/exhaustive.py) |
| Ordering | Permutations preserve aligned results | [Permutation tests](../tests/test_permutations.py) |
| Replay | A changed artifact fails at the appropriate stage | [Replay checks](../tests/test_replay.py) |
| Packaging | Correct declared version and accessible schema resources | [Distribution checks](../tests/test_distribution.py) |

Run the [source and installation checks](../README.md) separately. These tests measure software behaviour on synthetic data. Clinical effectiveness, user productivity and performance on other systems remain outside their scope.
