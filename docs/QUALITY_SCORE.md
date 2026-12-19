# Verification matrix

| Layer | Acceptance criterion | Evidence to reproduce |
| --- | --- | --- |
| Decision logic | Exact calls at the cutoff and stable string keys | [Threshold](../tests/test_threshold.py) and [input](../tests/test_input.py) checks |
| Four-row allocation | 176,000 feasible settings, 24,000 expected refusals, zero mismatches | [Independent enumerator](../benchmarks/oracle.py) and [comparison driver](../benchmarks/exhaustive.py) |
| Ordering | Permutations preserve aligned results | [Permutation tests](../tests/test_permutations.py) |
| Replay | A changed artifact fails at the appropriate stage | [Replay checks](../tests/test_replay.py) |
| Rule contrasts | Fixed orientation, status precedence, atomic writes and label handling | [Contrast tests](../tests/test_contrast.py) |
| Input integrity | Recomputed allocations, protected fields and complete tables agree | [Negative controls](../tests/test_contrast_validation.py) |
| Shared ranks | Attainable limits and sign masses match direct permutation counts | [Independent orders and limits](../tests/test_contrast_math.py) |
| Packaging | Correct declared version and accessible schema resources | [Distribution checks](../tests/test_distribution.py) |

Run the [source and installation checks](../README.md) separately. These tests measure software behaviour on synthetic data. Clinical effectiveness, user productivity and performance on other systems remain outside their scope.
