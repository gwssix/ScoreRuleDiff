# Reproduce ScoreRuleDiff 1.1.0

Download the complete [tagged source](https://github.com/gwssix/ScoreRuleDiff/releases/tag/v1.1.0) or its Zenodo version. Extract it to a short, writable path. Run the commands below from the directory containing `pyproject.toml`, `src` and `support`. Use CPython 3.11. The checks use only the standard library and the bundled source. No account, installed wheel or model is needed.

## 1. Check the implementation and run the examples

```text
python -I -B -S support/reproduce.py
```

The script checks the package files before importing them. It runs two synthetic examples in a temporary directory. Expect changed IDs A and C at cutoff 0.50 and remaining FN and FP counts of 0.5 at 25% withholding. Reordering the input deliberately fails strict replay, but comparison after registration finds no changed decisions. In the five-row example, the residual FP difference for Random minus Highest is negative in 12 orders, zero in 84 and positive in 24. Reversal probability is 0.10 under shared ranks. The same-rule control gives [0, 0].

## 2. Rebuild the public prediction panels

Create `raw`. Obtain [the prediction deposit](https://zenodo.org/records/21411487) as `raw/Zenodo_Deposit.zip`, still compressed, and [yardstick 1.5.0](https://github.com/tidymodels/yardstick/blob/v1.5.0/data/two_class_example.rda) as `raw/two_class_example.rda` using Download raw file. Follow the providers' conditions. The exact sizes and SHA-256 digests are in [panel_reader.py](panel_reader.py). File digests are verified before computation. Only a fixed CSV member and a prescribed numeric layout are read. No R object or external code is executed.

```text
python -I -B -S support/reproduce.py --data raw --receipt checks.json
```

Expect 37 panels, 185 replays, 179 feasible allocations, six shortages and the three pooled rows of Table 3. A shortage can be replayed successfully. Each of the 185 records contains 25 fields. Omit `--receipt checks.json` to avoid keeping a receipt. The optional path must be new. Keep all downloaded data, working directories and receipts private. Do not commit them.

To verify the historical baseline independently, save the unmodified [1.0.0 source archive](https://zenodo.org/records/25366107) as `code.zip`. Leave it compressed. Run `python -I -B -S support/public_check.py code.zip --data raw`. It checks the archived source digest and uses that implementation. Omit `--data raw` to check the original four-row example alone. The historical core has no paired contrast API. Strict replay is version-specific.

## 3. Check boundaries, aggregate results and timings

```text
python -I -B -S support/verify_tables.py
python -I -B -S support/verify_pairs.py
python -I -B -S support/verify_cost.py
python -I -B -S support/verify_orders.py
python -I -B -S support/reproduce.py --orders
```

- The first two scripts check the aggregate arithmetic, including 37 comparisons, 384 sign masses in 128 feasible contrasts and the independent general boundary grid of 5,422 cases. A partial intersection with exclusive rows on both sides belongs to this general test. The four study rules cannot produce that configuration on matched scores.
- The third script recomputes summaries from 144 saved synthetic measurements. The build labels `public` and `enhanced` identify the historical 1.0.0 baseline and development build. These measurements do not time a new 1.1.0 installation.
- The last two commands enumerate a finite score grid, first without the package and then with an API comparison. Allow several minutes for the full check. Expect 357,504 queries, 268,800 feasible results, 88,704 shortages, and 28,506 feasible queries with a tighter paired range. The oracle enumerates complete shared row orders before any paired result is compared. Each difference is right minus left in the specified pair. A zero mean has no reversal probability.

## 4. Rebuild the vector figures

With ReportLab and its bundled Vera fonts available, run `python -I -B support/render_figures.py figures_new` in a fresh environment. Choose a new destination. The workflow follows the API. Plots use aggregate values and recomputed task medians. The label Local identifies the measured development build. OpenAI Codex assisted with the rendering and validation code.

## Scope and identification

The 1.1.0 runtime has the same calculation modules as the enhanced development build. Only the version constant and its schema constraint changed within the runtime tree. [implementation.csv](implementation.csv) maps implementation symbols to files. The historical build identifiers in `aggregate_data.json` apply to the recorded experiment. For 1.1.0 use the tag, commit and the fingerprint in `reproduce.py`. The fingerprint is the SHA-256 of the compact JSON encoding of sorted relative path and file SHA-256 pairs under `src/scorerulediff`, relative to `src`, excluding bytecode caches.

These files contain aggregate summaries and synthetic measurements. They do not include person-level data, trained models, private score files or original inference runs. The aggregate checks cannot recover individual changes in the restricted datasets, verify original inference or establish clinical benefit.
