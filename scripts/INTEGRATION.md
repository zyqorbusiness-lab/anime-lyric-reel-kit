# Integrating lane patches

`master` stays clean and fast-forwardable; all merging happens on `integration`.

```
scripts/integrate.sh patches/*.patch     # apply in order, gate after each merge
scripts/integrate.sh --no-gate ...       # apply only
scripts/integrate.sh --status            # what is on integration right now
```

Per patch:

1. `git am --3way` - each lane's commit message survives untouched, nothing is squashed.
2. Full pipeline on the merged tree: `tools/make_reel.py examples/example-05/plan.json --lines
   examples/example-04/lyrics_source.txt`, then `qc.py`. The gate lines that matter are printed.
3. A patch that will not apply is reported and the tree is restored before the next one, so one awkward lane
   never blocks the rest.

Conflict policy: keep each lane's intent. Two lanes touching the same code usually means one owns the file and
the other needs an adapter, so resolve by hand, run the gate, and say in the merge commit which lane's shape
was kept and why.

When everything is green: `git switch master && git merge --ff-only integration`, then rebuild the checkpoint
bundle.

Baseline before any lane: `b4e967a` - 13 shots, median 1.29 s, entry gap 0 ms, exit gap -10..+60 ms, lyric gate
13 lines / 13 phrases, GATE: PASS.
