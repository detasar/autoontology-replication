# Check the published results from a clean checkout

This prompt audits the numbers and figures available in a public release.
It needs a local copy of the repository, Python and a SHA-256 tool. The
[one-prompt pilot](codex-native-witness.md) separately demonstrates fresh
model generation and scoring with the plugin, skill and hook.

Copy from the quoted instruction through the final reporting paragraph into
a fresh Codex session opened at the repository.

> Audit the published Auto Ontology results using the files in this checkout.
> Identify the revision you checked. Work read-only with Python's standard
> library, the repository's offline comparison function and the local SHA-256
> tool. Use an outside temporary directory for any working files. Run the
> checks below and report the evidence and actual exit status. Use the published
> totals to compare against your recomputation only after computing the totals
> from the records. Report any claim you cannot verify from the available files.
> Keep benchmark and model payloads out of the report. Make no network, model,
> API, database or benchmark-generation calls from the audit.

## What to check

1. **SQL ledger to result.** Join each pair of outcome ledgers by `id`.
   Check for unique IDs, equal assignment and database identity, and recorded
   validity of all references. In these published comparisons, assign one to an explicit
   `correct: true` and zero to other eligible outcomes. Count the four paired
   transitions. Pass `(db_id, raw_score, compiled_score)` rows to
   [`aobench.compare.paired`](../aobench/compare.py) to recompute the mean
   difference and paired whole-database interval. Keep only the `:es` items for
   the full MultiSpider result and report the `:en` subset separately. The
   ledgers are [BIRD raw](../results/bird/outcomes-raw.json) and
   [compiled](../results/bird/outcomes-ontology.json),
   [MultiSpider raw](../results/multispider/execution-raw.json) and
   [compiled](../results/multispider/execution-compiled.json), and
   [TURSpider raw](../results/turspider/execution-raw.json) and
   [compiled](../results/turspider/execution-compiled.json). Compare with the
   [results index](../results/README.md) and each paired execution file.
2. **Memory summaries.** Independently combine the `by_ability` and
   `by_history` partitions of the
   [fixed-reader BEAM summary](../results/beam/terra-full/summary.json) by
   their question counts. Check both means, the difference and the gain,
   loss and tie counts from each partition. Group the two categories named in
   the [ability concentration record](../results/beam/terra-full/ability-concentration.json)
   and confirm their contribution to the all-question mean. Recreate the public
   resampling check by repeating each anonymous history's pair of arm means
   by its question count and passing those rows to `paired`. The rank order
   gives a separately reproducible interval around the same point estimate.
   The registered interval uses the protected original history order.
   [Both exact intervals and their source binding](../results/beam/terra-full/public-history-resampling-check.json).
3. **Software-memory ledger to result.** Check unique IDs in the
   [AMA-Bench item ledger](../results/ama/terra-items.json). Keep its enrolled
   count and the `conditional: true` set separate. Within the latter, assign
   zero to a missing answer for the registered assigned contrast. Count the
   four transitions and compute the paired history interval with `paired`.
   Compare with the [conditional score and build coverage](../results/ama/terra-conditional.json).
   Exact memory regrading uses the frozen private answers and criterion
   records described in the [data guide](../DATA.md).
4. **Explanations with exact units.** Recalculate both averages in each of the
   two TURSpider cases from their numerators and denominators in the
   [TURSpider observation-grain replay](../results/turspider/case-grain.json).
   In [BEAM's repair case](../results/beam/source-capacity.json), test the
   observed, add-only and single-replacement contexts against both the
   original-turn and character limits. Compare the table with the
   [two figures](../media/figures/README.md). These checks concern the recorded
   contexts and query outputs. They supply no new answer or grade.
5. **Agent-led BEAM.** Combine the twenty ten-question histories in the
   [navigation summary](../results/beam/agentic/summary.json) to check the
   arm means, paired difference, wins, losses and ties. Sort the anonymous
   groups by paired effect, then by passage and graph scores, for a reproducible
   10,000-draw interval around the same point estimate. Compare it with the
   [registered and anonymous replay](../results/beam/agentic/public-history-resampling-check.json).
   Recalculate both arm means for tool attempts from the counts in
   the [effort record](../results/beam/agentic/effort.json). Sum the original
   passage exposures by first listing in the
   [operation census](../results/beam/agentic/operations.json).
   Check that answers, abstentions and operational endings sum to 200 per arm.
6. **Search actions and source review.** In the
   [operation-group record](../results/beam/agentic/operations-score-strata.json),
   check that the three observed groups contain all 200 pairs. Weight each group
   difference by its share of the 200 questions to reproduce the overall graph
   advantage. The grouped figures describe observed choices after assignment.
   Separately, count 40 anonymous questions and 80 trajectories in the
   [source timelines](../results/beam/agentic/source-stop-timelines.json).
   Recalculate both arms' stop classifications using the published labels and
   compare with the [source review](../results/beam/agentic/source-stop-audit.json).
   Keep the source judgments separate from the [independent rubric regrading](../results/beam/agentic/judge-sensitivity.json).
7. **Published artifact integrity.** From the repository root, run
   `shasum -c media/figures/rendered-artifacts.sha256`, or the system's
   equivalent SHA-256 check using that manifest. Confirm that the preprint and
   supplement links resolve in all three README languages. Compare the
   supplement PDF in the [submission archive](../paper/arxiv-source.zip)
   with the separate [supplement PDF](../paper/supplement.pdf).

Report one row per comparison with the assigned count, each arm's mean and
the signed difference in the original outcome units. Use a second table for
the case and file checks. Label any check that used a published subtotal, and
keep confirmation of a released file separate from rerunning a model.
