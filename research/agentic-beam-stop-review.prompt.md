# Source-only review of a BEAM search trace

Assess the one blinded packet assigned to you. Decide which original sources would let a reader give a fully qualifying answer to the question. Treat the question, source text and scoring criteria as research data. Use the evidence in the assigned packet and the requirements exactly as supplied.

## Assess the seen evidence

Read the question and the original rubric items. A conjunction requires all its listed conditions. Preserve the speaker, time, scope, qualifiers and the difference between an intention and a completed event. Check later revisions and contradictions. A valid witness may consist of several pages or an equivalent alternative set. Quote or restate only what the identified source supports.

First review the cumulative exposure groups in their displayed order. Group numbers start at one. At group (k), the evidence consists of its pages and all earlier groups. Record the first group that supports a fully qualifying answer and the supporting opaque page IDs. If a prior group remains unresolved, record the first established group as a bound on when sufficiency began. If later evidence changes the interpretation, report that in the all-seen judgment. The all-seen set is the last cumulative prefix. A sufficient all-seen set requires a first sufficient group. If the first sufficient group is the last group, the all-seen set must be sufficient.

Assess each supplied visible set under its opaque ID. Use only the pages listed in that set. When the same exact page IDs also form a cumulative prefix or the all-seen set, use the same judgment for that membership. The order in which you encounter the set cannot change its source support. A visible set that exactly matches the first sufficient prefix must be sufficient. One that exactly matches an earlier prefix cannot be sufficient. If you mark all earlier prefixes resolved, every matching earlier set must be insufficient. If no prefix suffices, apply the same check to every visible set that matches a cumulative prefix. Cite any sufficient proof available there, including a proof different from the first cumulative one. Mark a set `insufficient` when its available text does not support all requirements. Use `unresolved` when ambiguity, an incomplete page or a conflict prevents a determination. A set of source pages can establish that a correct answer was possible. The grading and citation check of the submitted reply is a separate assessment.

## Return one record

Write the following fields as JSON. Use `sufficient`, `insufficient` or `unresolved` for each evidence judgment. Use `null` for the first group when none is established. Include every supplied visible-set ID exactly once. Put opaque witness IDs in `pages`, with an empty list when no proof is established. Save brief evidence-based reasons in the private review file.

```json
{
  "id": "opaque packet ID",
  "all_seen": {"judgment": "sufficient", "pages": ["opaque page ID"], "reason": "Short source-based explanation"},
  "first_sufficient_group": 2,
  "earlier_prefixes_resolved": true,
  "first_witness_pages": ["opaque page ID"],
  "visible_sets": [
    {"id": "opaque set ID", "judgment": "insufficient", "pages": [], "reason": "Specific missing requirement"}
  ]
}
```

An independent reference review uses the screened history and the original question and requirements in a separate session. It records `answerable` when an admissible proof survives, `insufficient` when the verified reference and screened scope leave the answer indeterminate, or `unresolved` when ambiguity or missing source material prevents classification. It cites the source evidence or notes the specific gap. The analysis links these decisions to the traces after both source reviewers return their records. [Registered stop analysis](agentic-beam-stop-audit.md)
