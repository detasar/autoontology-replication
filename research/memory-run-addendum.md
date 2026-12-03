# Frozen memory input verification

Recorded before official memory inference on 27 November 2026. The original BEAM Parquet and AMA JSONL are verified against the published source SHA-256 before projection. The paired conditions read the same approved projections.

BEAM retains all 20 histories and all 5,732 original message positions. A quarantine marker replaces 44 sensitive or ambiguous content fields across four histories, preserving their chronological positions. Their original size was 222,195 characters out of 12,232,071 source history characters. Other recognized patterns were masked at the field level. All 400 question texts, 40 supplied ideal responses, and 1,051 rubric nuggets match the pinned source. The official extra message metadata enters neither the graph nor the answer prompt.

The primary BEAM estimate uses all 400 assigned questions. A descriptive secondary comparison restricts to the 16 histories without a whole-message quarantine. It reuses the same predictions and scores and uses the same database-free history-cluster rule. It measures sensitivity to the inclusion of those histories. Differences may also reflect the contents and size of the retained sources.

AMA retains all 288 questions over the 24 eligible software trajectories. Its private projection preserves 4,916 task, action or observation positions after explicit masking. The pinned original pool remains 36 software histories with 432 questions. [Source validation](preflight/memory-source-validation.json) · [AMA eligibility](preflight/ama-eligibility.json)

The native code is frozen at commit 119a38820331f92bf2f212f788a53c9febec45b2 for these phases. The independent GPT-6.2 Astra review evaluated the exact candidate through the user-authorized OpenAI fallback. The 77 offline tests passed. The same final code built both synthetic histories, answered both questions per arm, and obtained both blinded verdicts per arm on a dedicated local PostgreSQL catalog. These small synthetic cases verify the route and instrument behavior.
