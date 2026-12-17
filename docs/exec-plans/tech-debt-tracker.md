# Compatibility constraints

| Constraint | Consequence | Coverage |
| --- | --- | --- |
| Strict version matching | Preserve the original executable environment for replay | [Replay tests](../../tests/test_replay.py) |
| Exact score representation | Switching decimal and binary64 can move a tie boundary | [Allocation tests](../../tests/test_allocation.py) |
| Per-row records | Storage use grows with the number of observations | [Recorded outputs](../API.md) |
