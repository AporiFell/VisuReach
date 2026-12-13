# MIE-01 P05 · cache study

Run in this directory with an unoptimized Python 3.12 interpreter. Standard library only. Each run writes only in disposable local temporary directories plus your selected stdout file. Do not use -O, which disables the study assertions.

```sh
scratch=$(mktemp -d)
python3 -B study.py > "$scratch/replay.json"
python3 -B verify.py "$scratch/replay.json"
cmp receipts.json "$scratch/replay.json"
```

PLAN.md and expected.json were committed before implementation. The study consumes only the patches, seed check and budgets. The verifier alone consumes the expected groups and decisions. One supplementary 24576 B run per strategy was added after the two registered budgets both fit one current working set. It cannot replace either primary result.

In receipts.json each row follows expected.json order. Each operation is [node, opaque cache key, hit, charged bytes]. The ticket digest resolves to the matching event in tickets. Follow nodes into records, then recipe.parents in order. Keys are scoped, records describe computation and are shared only in this public synthetic audit projection. No record is a delivery capability. The full arm bypasses file storage. Capacity replay uses the declared last change row, independent of the study key builder. No tool invocation, inference, physical disk, or wall-time benchmark.
