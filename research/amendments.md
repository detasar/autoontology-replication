# Amendments before benchmark generation

Recorded 27 November 2026. The registration commit preserves the earlier protocol. The initial split and model amendments preceded BIRD inference. The dated instrument amendments apply before inference in their respective phases.

The [multilingual evaluator amendment, version 1](multilingual-metrics.md) adds
full-cohort secondary author metrics and evaluator-only legacy TEXT decoding.
Historical BIRD scoring and native model-tool decoding retain their existing behavior.

## Model role update

Use **GPT-6.1 Sol** with low reasoning via the OpenAI Responses API for structured compilation and answering. The routine generation slot stays at **GPT-5.4 Nano** (`gpt-5.4-nano-2026-03-17`) with effort none. Each paired arm uses the same answer model. A synthetic model call confirmed that GPT-6.1 Sol accepts a strict function, returns the expected typed arguments and reports the requested model. An existing local key authenticated to `GET /v1/models` with HTTP 200. Model probe outputs contain only synthetic values.

The authors' fixed-prompt rows for the revised BIRD SQLite edition report 88.0% for GPT-6.1 Sol, 90.0% for Claude Opus 5.5 and 54.0% for GPT-6 Luna. Those published results changed the planning choice from Luna to Sol. They anchor the choice of capability tier under the authors' settings. The study separately measures quality, time and usage under its own prompts, models and tools. [BIRD Mini-Dev updated baseline table](https://huggingface.co/datasets/birdsql/bird_mini_dev/blob/5b256b5a9c17478f06ed6912612e9a14d17065c8/README.md#baseline-results) · [OpenAI pricing](https://developers.openai.com/api/docs/pricing)

For AMA-Bench's binary open-ended score use the reference factual correctness, completeness and relevance criteria. The fixed OpenAI judge is GPT-5.4 (`gpt-5.4-2026-03-05`), effort none, with strict yes/no parsing. A synthetic exact-agreement answer returned the expected verdict. This judge and parser differ from the benchmark paper's Qwen3-32B adjudication. Report lexical F1 separately when available and separate technical judge failures from binary scores. [AMA-Bench paper](https://proceedings.mlr.press/v306/zhao26bs.html) · [Reference scorer](https://github.com/AMA-Bench/AMA-Bench/blob/ddfd319e0be33424288c13806f1eafc63e625b59/utils/evaluation_metrics.py)

## BIRD SQLite database edition

Use the 11 official `harbor-minidev1024-r1` seeds that accompany the corrected 2026 questions. Extract the regular file `/opt/dii/seed.sqlite` from the immutable seed layer of each linked image, verify the layer and seed SHA-256, and open the standalone SQLite copies as immutable. Five of the 11 database files differ byte-for-byte from the earlier full Dev archive. That earlier archive executed the same 500 reference queries with three empty results. On the Harbor seeds, all 500 references execute and return nonempty results. These checks measure the reference input, before model generation. [Owners' release manifest](https://huggingface.co/datasets/birdsql/bird_mini_dev/blob/5b256b5a9c17478f06ed6912612e9a14d17065c8/data/manifest.json) · [Official Harbor environment](https://hub.harborframework.com/datasets/birdsql/bird-mini-dev) · [SQLite seed images](https://hub.docker.com/r/3036197201/bird-mini-dev-sqlite/tags)

## Exact assigned cohort sizes

| Task | Primary assigned unit |
| --- | --- |
| BIRD | All 500 questions across 11 SQLite sources |
| BEAM | All 400 questions across 20 complete conversations in the smallest `100K` data tier, described as 128K in the paper |
| AMA-Bench software | All 288 questions across the 24 eligible software trajectories, screened from 36 original trajectories with 432 questions |
| Spanish MultiSpider | All 1,034 Spanish Dev questions over 20 databases |
| Turkish TURSpider | All 1,034 Turkish Dev questions over 20 localized databases |

Choose small published evaluation splits and retain each split's eligible coverage. Previous subset proposals were made before benchmark inference and have no scored outputs. The five primary suites assign 3,256 questions. The Spanish phase also includes 156 English counterparts for the separate paired-language contrast. The original preregistered per-database hash selects those counterparts after source ID, database and SQL alignment. The English control is a diagnostic within phase 4.

AMA-Bench eligibility was set before the model calls. The eligible set includes all 24 histories whose task scope and available text meet the registered requirements. The software QA result is conditional on that screening, so the article reports the retained 24 histories alongside the original 36. The exact selection record contains IDs and exclusion categories.

## Runtime settings

Both memory builds retain the pinned default 12,000-character extraction window and use the upstream `CONVERSATION_EXTRACT_KNOWN_CAP=64` setting. It caps the number of previously extracted nodes repeated in each prompt. The history remains complete. Record retained turns and graph size. [NVIDIA BEAM configuration notes](https://github.com/NVIDIA/auto-ontology-eval/tree/871bb9244ae8efc57a950721e4496dbb4c3adbb5/conversation/beam_benchmark)

The SQL runner validates both the configured connection and PostgreSQL's reported listener. The study deployment uses the same port number on the host and inside its dedicated PostgreSQL container. Connections with remapped host ports fail its current identity check.

## Instrument corrections, 27 November 2026

The memory coverage projection explicitly casts LangChain's SQL `json` metadata to `jsonb` before adding the vector hash. Collection identities, scope checks and content/vector fingerprints are retained. BEAM ordinary questions use the pinned NVIDIA downloader's empty reference default when `ideal_response` is absent; abstention references must remain nonempty strings, and every official atomic rubric remains mandatory. No source data or gold is substituted.

Quoted credential assignments are masked as complete values, including escaped quotes and whitespace; malformed assignments fail before outbound use. Native retrieval errors swallowed by the pinned vector and semantic helpers are detected with an answer-local context and block the reader. Empty vector retrieval in a validated nonempty scope also blocks it. Legitimate graph zero results retain ordinary vector fallback. Judge attempt and terminal receipts share one UUID, including unknown-cost outcomes, without adding retries or benchmark content.

MultiSpider comparisons validate the full Spanish/English assignment before reporting Spanish primary outcomes (1,034 assigned), English diagnostics (156 assigned), and available aligned language contrasts separately. Missing, unknown and generation-failed SQL outcomes contribute zero to assigned accuracy while remaining unobserved; generated invalid SQL remains observed incorrect. These corrections do not change cohort assignment, pairing, native retrieval calls, prompts, inference limits or other suites' estimands. Synthetic offline regressions cover these boundaries; they do not establish live graph ingestion or benchmark performance.


## Final pre-inference privacy and reporting corrections, 27 November 2026

BEAM preparation alone quarantines an entire source message content field when
the scanner raises its dedicated malformed/ambiguous sensitive-assignment or
unresolved private-key/bearer signal. It emits one neutral marker and retains
source turn position, role, session, anchor, all 20 histories and all 400 questions.
Unexpected schemas and ambiguity in QA, rubrics, references or anchors still fail;
AMA and global outbound scans keep strict rejection. Quarantine counters count
fields once and sum their original Unicode character lengths before marker
removal. Pattern counts exclude partial work on quarantined fields. No original
fragment is retained or logged by the quarantine path.

Every matched Authorization assignment now raises the dedicated sensitivity
signal for the entire original field before bearer masking or other substitutions.
The shared detection scans all matched keys, including keys embedded inside another
assignment's value. Case, quotes, underscore/hyphen namespaces and key/delimiter
line whitespace follow the existing assignment matcher. No Authorization value or
tail is parsed: quoted values with same-line comma/semicolon parameters, folded
headers, mask markers and suffixes all require whole-field quarantine in BEAM
transcript content and strict rejection everywhere else, including raw outbound
scans. Diagnostics contain no source fragments. Other bounded credential assignments
remain supported; ambiguous unquoted multiline continuations fail closed. Complete
standalone bearer/PEM masking and other pattern guards remain.

The pinned BEAM message schema's three verified additional metadata keys are
accepted and type checked: `id` is an integer, `index` and `question_type` are
nullable strings. These keys are discarded, while any unrelated key still fails.
Only role/content/time anchor and chronological list positions enter the transcript
projection. Source SHA binding and the 20-history/400-question assignment remain
unchanged. The reported 5,732-message source count is for the coordinator to
reverify on the exact candidate; this correction used synthetic inputs only.

Prediction-side SQL `evaluator_error` is unmeasurable and excluded from observed
score N while retaining its status, assigned zero and full generated count. The
score run is partial; generated invalid queries remain observed incorrect. Full
Spanish primary (1,034) and English diagnostic (156) assignment, AMA 24/288,
held-fixed models, pairing, prompts and native inference paths are unchanged.
These are instrument corrections, not new private preflight or benchmark results;
the coordinator must verify the exact resulting candidate separately.
