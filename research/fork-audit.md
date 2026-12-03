# Star-ranked NVIDIA fork audit

The GitHub snapshot was checked on 27 November 2026. It covers the first ten Auto Ontology forks and first five Auto Ontology Eval forks returned by the star-sorted endpoint. Within tied star counts, GitHub's returned order determines the displayed rank. Each default branch was compared against the exact upstream main commit linked below.

| Fork | Rank within project | Stars | Fork-only commits | Upstream commits absent |
| --- | ---: | ---: | ---: | ---: |
| [aa523656718-cloud/auto-ontology](https://github.com/aa523656718-cloud/auto-ontology) | 1 | 82 | 0 | 190 |
| [Shards-inc/auto-ontology](https://github.com/Shards-inc/auto-ontology) | 2 | 2 | 0 | 175 |
| [jangshikchoi/auto-ontology](https://github.com/jangshikchoi/auto-ontology) | 3 | 1 | 0 | 188 |
| [JaewooShin80/auto-ontology](https://github.com/JaewooShin80/auto-ontology) | 4 | 1 | 0 | 190 |
| [lee-ji-hoon/auto-ontology](https://github.com/lee-ji-hoon/auto-ontology) | 5 | 1 | 0 | 192 |
| [Sunil56224972/auto-ontology](https://github.com/Sunil56224972/auto-ontology) | 6 | 1 | 0 | 192 |
| [ashkangoleh/auto-ontology](https://github.com/ashkangoleh/auto-ontology) | 7 | 1 | 0 | 187 |
| [muhit009/auto-ontology](https://github.com/muhit009/auto-ontology) | 8 | 1 | 0 | 201 |
| [valentinshenfeld/auto-ontology](https://github.com/valentinshenfeld/auto-ontology) | 9 | 1 | 0 | 148 |
| [HossamTabana/auto-ontology](https://github.com/HossamTabana/auto-ontology) | 10 | 1 | 0 | 148 |
| [Shards-inc/auto-ontology-eval](https://github.com/Shards-inc/auto-ontology-eval) | 1 | 2 | 0 | 60 |
| [q-qp-p/auto-ontology-eval](https://github.com/q-qp-p/auto-ontology-eval) | 2 | 1 | 0 | 62 |
| [cafzal/auto-ontology-eval](https://github.com/cafzal/auto-ontology-eval) | 3 | 1 | 0 | 67 |
| [vitaly-z/auto-ontology-eval](https://github.com/vitaly-z/auto-ontology-eval) | 4 | 0 | 0 | 60 |
| [metatxn/auto-ontology-eval](https://github.com/metatxn/auto-ontology-eval) | 5 | 0 | 0 | 9 |

All 15 default branches were ancestors of their upstream snapshots. This check found no fork-only code or benchmark artifact on those branches. It measures the public default-branch histories at the recorded revisions. The separate Nidra fork describes functional graph-management tests and is useful context for implementation choices.

[Library upstream snapshot](https://github.com/NVIDIA/auto-ontology/commit/086b25ec1dbaa8f5911fb746f691d113654b650c) · [Evaluator upstream snapshot](https://github.com/NVIDIA/auto-ontology-eval/commit/871bb9244ae8efc57a950721e4496dbb4c3adbb5) · [Machine-readable comparison](preflight/fork-audit.json) · [Nidra](https://github.com/sophia-labs/nidra)

## 3 December follow-up

The star-sorted endpoint returned a slightly different set of tied forks. The most-starred library fork had 81 stars and its default branch was 306 commits behind the upstream snapshot. The leading evaluator fork had two stars. All ten library forks and all five evaluator forks in this snapshot were upstream ancestors. Their default-branch benchmark material comes from those upstream histories. The dated record pins every fork and upstream head for replay. [December comparison record](preflight/fork-audit-2026-12-03.json) · [Library fork list](https://api.github.com/repos/NVIDIA/auto-ontology/forks?sort=stargazers&per_page=10) · [Evaluator fork list](https://api.github.com/repos/NVIDIA/auto-ontology-eval/forks?sort=stargazers&per_page=5)

Nidra is a separately examined derivative that stores the catalog in gardend. Its README reports matching 1,068 data-access reads against a reference implementation. The benchmark section directs readers to NVIDIA's evaluation repository. Those published read checks measure compatible catalog behavior. [Nidra at the inspected revision](https://github.com/sophia-labs/nidra/blob/5d2d679c50348435f9a9f503d6c277f61aa1bff1/README.md)
