# Handling research data

- Use only synthetic examples in public reports and issue descriptions. Remove credentials, identifiers, paths, scores, labels and case details from diagnostic material.
- Work on private data outside the checkout. A run may contain observation and group keys, outcomes and per-row contributions. Comparison results can identify the affected observations.
- Keep the original manifests and digests in a trusted location. Matching hashes establish consistency relative to those records. A party able to replace both data and reference hashes could replace that evidence.
- Check the actual file inventory before sharing. Ignore rules cannot remove a file that is already tracked.
- When reporting a defect, supply a minimal synthetic input, package version, expected result and failing stage. Avoid attaching real runs.
