# Recovering and comparing runs

A run is staged in a fresh location. Keep the original directory names and preserve input files byte for byte. A changed line ending or reordered input can invalidate replay even when the decisions agree.

1. Read the first failed step in `validation.json`. Later steps may be unverified.
2. Recover the matching source, target and package version when checking historical identity.
3. For an intentional input change, register a separate directory and generate another run.
4. Compare the two runs by key with explicit permission for the intended change. A different observation set or changed labels invalidates the pairing.

[Recovery checklist](Troubleshooting.md) · [Output definitions](API.md)
