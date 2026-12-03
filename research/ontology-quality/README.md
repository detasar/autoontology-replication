# Intrinsic quality of the generated catalogs and graphs

A relationship can be well formed and connect the wrong entities. A correct relationship can fail to reach the answering model. The evaluation follows each artifact through structural constraints, fidelity to its sources, coverage within a defined scope, and use in the task. This follows the quality dimensions of Zaveri et al. and the use of explicit constraints and test cases in linked-data evaluation. Each row has its own eligible population and evidence. [Zaveri et al., §4.2](https://doi.org/10.3233/SW-150175) · [Kontokostas et al.](https://doi.org/10.1145/2566486.2568002) · [W3C Data Quality Vocabulary](https://www.w3.org/TR/vocab-dqv/)

![A BIRD join has zero identity matches across 19,568 returned pairs. Both memory graphs have valid references and differ in subject coverage.](../../media/figures/ontology-quality-checks.png)

## What the outputs represent

The SQL compiler links named terms and attributes to physical tables, columns, join endpoints and stored SQL. The memory builder stores objects and statements, directed relationships, and pointers to original text. We evaluate those native records. OntoClean asks about taxonomic subsumption and class metaproperties, and OntoQA describes properties such as inheritance richness and populated schema classes. Those measures require a domain class hierarchy or a class-to-instance schema. OWL satisfiability is defined for supplied logical axioms. The two native outputs here supply no such taxonomy or axiom set. OOPS! documents ontology modeling pitfalls, which motivates inspecting specific defects against an explicit expectation. Counts of relationship names or coverage of table labels describe the generated artifacts in their own terms. [OntoClean](https://doi.org/10.1145/503124.503150) · [OntoQA](https://corescholar.libraries.wright.edu/knoesis/660/) · [OWL 2 Direct Semantics](https://www.w3.org/TR/2012/REC-owl2-direct-semantics-20121211/#Inferences) · [OOPS!](https://oops.inf.uva.es/)

## SQL catalogs

| Measure and unit | BIRD | Spanish MultiSpider | Turkish TURSpider |
| --- | ---: | ---: | ---: |
| Physical columns with a direct semantic label | 687/800 | 375/439 | 387/439 |
| Locally declared directed key pairs mapped into the semantic catalog | 104/104 | 63/63 | 48/49 |
| Original key pairs missing from the localized physical catalog and reconstructed | — | — | 4/15 |
| Stored named bridge expressions verified at exact source identity and row multiplicity | 3/3 | One documented singer–concert replay matches all 10 pairs | 1/2 executes unchanged and matches expected pairs |

The directed-key measure counts different roles separately. The Turkish shortfall is the same-column concert declaration. SQLite reports a foreign-key mismatch, and the compiler's self-reference guard skips it. The original cross-table equality still recovers all ten concert pairs. The four reconstructed keys are measured against the 15 relations absent from the localized physical input. The two denominators describe different opportunities for repair. [Catalog inventory](../../results/structure/README.md) · [BIRD bridge replay](../../results/structure/bird-bridge-row-replay.json) · [Spanish bridge replay](../../results/structure/multispider-compiled-catalog.json) · [Turkish bridge and key checks](../../results/structure/turspider-compiled-catalog-audit.json)

For inferred relations, record target membership, multiplicity and semantic identity separately. Four of nine additional BIRD proposals map every observed distinct nonnull source value to a target value. A stronger identity witness exists for the defective Card Games route. The default join matches an external ID to a translation row number and returns 19,568 pairs. The declared card UUID agrees on zero of those pairs. The native tool offers that join in a controlled lookup. This is a demonstrated catalog defect. The terminal query audit found no use of those columns in the saved BIRD responses. [All inferred candidates and their value support](../../results/bird/inferred-join-census.json) · [Native lookup replay](../../results/structure/bird-card-join-presentation.json) · [Submitted BIRD queries](../../results/structure/bird-terminal-exposure.json)

A stored bridge can satisfy one validator and still fail its target engine. The Turkish transcript expression exposes two resolved joins and fails SQLite on its projection qualifiers. Editing three prefixes recovers all 15 original rows with the same joins. Role tests need their own source witnesses. Turkish airport arrivals and departures both return Albany on a symmetric data instance. Redirecting 11 arrivals in a transient copy separates the winning cities. [Transcript validation and SQL replay](../../results/structure/turspider-compiled-catalog-audit.json) · [Role observability](../../results/structure/turspider-flight-role-observability.json)

## Memory graphs

We run W3C SHACL Core on an analysis projection. Each native edge has its own RDF focus node, original direction, role, derived flag and citation coordinates. That preserves distinct native rows even if two rows share endpoints. Native node kinds identify objects, statements and events. The projection preserves histories, with each citation referring to a passage position in the source history. The tests use no entailment. Positive and negative fictional controls exercise a reversed date, a missing passage, a cross-history relation and a duplicate subject. Each record supplies one endpoint value on each side by construction. The shape tests that those values resolve to the independently projected node inventory, that the endpoints share a history and that citation coordinates resolve. The results count distinct conforming focus nodes under each shape. [SHACL recommendation](https://www.w3.org/TR/2017/REC-shacl-20170720/) · [RDF graph definition](https://www.w3.org/TR/2014/REC-rdf11-concepts-20140225/#section-rdf-graph) · [Exact shapes](graph-quality-shapes.ttl)

| Check and eligible record | BEAM, 20 histories | AMA-Bench, 23 completed histories |
| --- | ---: | ---: |
| Valid source, target, shared history and indexed citation on an active edge | 15,638/15,638 | 2,908/2,908 |
| Both endpoints are statements on a semantic-layer edge | 5,531/5,531 | 2,697/2,697 |
| Subject link goes from a statement to an object | 7,351/7,351 | 190/190 |
| An existing statement has at most one subject link | 8,004/8,004 | 913/913 |
| An existing statement has a subject link | 7,351/8,004 (91.8%) | 190/913 (20.8%) |
| Both endpoints carry an event tag on a time-order link | 3,166/3,293 (96.1%) | No eligible links |
| Strictly increasing, present calendar dates on a rule-derived time-order link | 2,710/2,710 | No eligible links |

The two subject rows illustrate the difference between satisfying a cardinality constraint and representing a fact. Seven AMA-Bench graphs have no subject links. Five contain no object node. The same builds contain 2,251 semantic refinement links and 427 stored revision links. The software output stores zero semantic time-order links, so the two temporal shape checks have no eligible records. Its two event-tagged nodes are undated. The two memory evaluations have different sources and build profiles. These counts describe the graphs the study used. [BEAM conformance results](../../results/structure/quality-shacl/beam.json) · [AMA-Bench conformance results](../../results/structure/quality-shacl/ama.json) · [Software relation origins](../../results/structure/ama-relation-validation.json)

The pinned native arithmetic check found no self-loops, prohibited reciprocal pairs or reversed stored dates in BEAM. There are 2,980 time-order links with both dates, including five within the same calendar day. A further 313 lack a date on one or both ends. The 127 SHACL event-tag failures are all in the non-derived group. A failure identifies a mismatch between the edge's stated role and its endpoint tags. Reading the source is necessary to distinguish a bad relation from a missing tag. [Native structural check](../beam-intrinsic/structural-checks.json) · [Endpoint categories and stored dates](../../results/structure/beam-independent-structure.json)

The ordered reach of present facts is a separate coverage measure. Only 5,280 of 12,457 same-history pairs of known dated events have a forward path. No path runs in the reverse direction. A sparse rule used in eight large histories explains all 7,177 missing paths under this definition. The source does not establish a claim about events missed in extraction. Refinement cycles occur in seven BEAM and 17 AMA-Bench histories. These cycles matter for applications that require a strict hierarchy. NVIDIA permits mutual refinement when each statement contributes detail, so we describe those cycles separately from rule violations. [Date paths and rule replay](../../results/structure/beam-temporal-chain.json) · [BEAM refinement components](../../results/structure/beam-refines-cycles.json) · [AMA-Bench components](../../results/structure/ama-relation-validation.json) · [Native rule](https://github.com/NVIDIA/auto-ontology/blob/e83ea37c74408bf1babdc6a2f75a0abd9f85f7a7/auto_ontology/conversations/semantic/audit.py#L103-L106)

## Does the source support the graph?

The shape engine checks references and types. Two independent model reviewers check whether the actual passages establish the claim. In a history-stratified sample of 36 stored BEAM relations, both reviewers found full support for 17 from the link citations and 27 after reading endpoint sources. Among the 17 subject links in that sample, the corresponding counts are five and 14. For a request about a weather app, the subject's own passage establishes who was speaking. For a movie-weekend budget, the subject node cites two different weekends and the intended event remains ambiguous. The full graph can connect many more passages through a shared topic. Hiding those subject links in an offline replay leaves all cited passages present and lowers median link-only source reach from 85.02% to 0.54%. These are facts about source routes and their content. Actual exposure depends on the search trace. [Independent reviewer counts](../../results/structure/beam-edge-source-support.json) · [Two subject examples](../../results/structure/beam-subject-links.json) · [Reach with and without subject links](../../results/structure/agentic-beam-relation-paths.json)

Coverage is measured from the source in a second sample. The reviewers found matching stored claims for the same 35 of 40 sampled user statements. They found the original selected message among the citations for 32. In one case the matched graph records kept the savings goal and deadline. Those records left open whether the balance was still below the goal. The 40 claims represent sampled user messages. The 36-edge review starts from relationships the graph already stores. Both units and the reviewers' agreement are reported. [Source-first sample](../../results/structure/beam-source-first.json) · [Original sample and instructions](../beam-intrinsic/frame-and-sample.json)

The paired task results answer a further question. How often did the modeled distinctions reach the reader or affect the executed query? The frozen BEAM repair follow-up was cited by six nodes and eight links, but it was missing from the graph-assisted reader's saved text. In BIRD a physical flag corrected a particular filter, and the Financial ranking error survived a richer catalog. High structural conformance can coexist with both of these outcomes. [Fixed-reader cases](../bird-beam-comparison.md) · [Catalog effectiveness](../../results/bird/README.md)

In a descriptive check within each memory benchmark, ranking histories by the share of their statements with a subject did not rank them by bigger paired gains. Spearman's rank correlation was −0.26 across 20 BEAM histories and −0.30 across the 23 AMA-Bench histories. Omitting one history at a time gives ranges of −0.36 to −0.18 and −0.39 to −0.22, respectively. Two of the seven software histories with no subject links still improved. This association uses one point per history, conditions on the stored graphs and answers and leaves the effect of adding an individual subject link open. [Definitions, aggregate and source hashes](../../results/structure/quality-shacl/subject-coverage-vs-fixed-reader.json)

## Repeat the conformance checks

Run the read-only projection on the restored native catalog. Use the BEAM scope file from the registered build or the 23 AMA-Bench scope names mapped from the accepted histories in the [continuation record](../ama-successful-build-continuation.json). With an isolated catalog containing the exact BEAM snapshot, the optional scope list can be omitted. Keep projection files with the protected replay inputs. The SQL has no original source text, and it retains private instance and scope identifiers. The published reports contain counts and SHA-256 digests. [Read-only SQL](../../analysis/graph-quality-projection.sql) · [Validation program](../../analysis/validate_graph_quality.py) · [Data access](../../DATA.md)

```sh
umask 077
psql -X -qAt -v ON_ERROR_STOP=1 \
  -v scopes_json="$(cat "$AO_QUALITY_SCOPE_LIST")" \
  -f analysis/graph-quality-projection.sql > "$AO_QUALITY_PROJECTION"
python -B -m analysis.validate_graph_quality \
  --projection "$AO_QUALITY_PROJECTION" \
  --output "$AO_QUALITY_REPORT"
```

The recorded versions are pySHACL 0.31.0 and RDFLib 7.6.0. Compare the chosen report with the checked-in BEAM or AMA-Bench JSON. The digest of the parsed projection is independent of JSON indentation. [Stored reports](../../results/structure/quality-shacl)
