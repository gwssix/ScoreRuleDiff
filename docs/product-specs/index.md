# Scope

**Input** — A registered table of finite binary prediction scores, optional group IDs and optional binary labels.

**Output** — Threshold decisions, withholding weights, optional remaining-error metrics, replay checks and changes between compatible runs. The enhanced source also supports a [shared-rank contrast](../Contrast.md) between two withholding rules.

**Boundaries** — The caller supplies a reliable mapping from keys to observations, a valid score scale and a permitted use for the data. The audit works entirely downstream of training. It makes no assumption about how a reviewer would handle a withheld observation.

[Complete field definitions](../API.md)
