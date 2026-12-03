# What the SQL reference answers require

The audit reruns the published SQL on the frozen SQLite files. It began during the Spanish answering stage and uses the original references and source data. The table counts queries, with one count for each published Spanish, Turkish or BIRD item. MultiSpider's English anchors use the same databases and reference SQL as their Spanish counterparts. [Source revisions](../DATA.md) · [Per-database counts and digests](../results/structure/sql-reference-shape.json)

| Reference edition | Queries executed | Empty outputs | Outputs with repeated rows | Explicit outer order and at least two distinct rows |
| --- | ---: | ---: | ---: | ---: |
| BIRD Mini-Dev SQLite | 500 | 0 | 2 | 125 |
| MultiSpider Spanish | 1,034 | 49 | 43 | 58 |
| TURSpider Turkish | 1,034 | 27 | 46 | 59 |

Unordered set equality accepts a result after duplicate rows are removed or its rows are reordered. An executable query with an empty result matches an empty reference even when its filter expresses a different condition. The Spanish author scorer instead compares SQL structure after key normalization and ignores literal values and DISTINCT. The Turkish author scorer keeps row order and repeated rows under its prediction normalization. A query can therefore earn different credits across measures without changing its output. [Registered scoring rules](multilingual-metrics.md)

## Spelling a city and storing a route code

The flight databases supply 80 reference positions each. Thirty Spanish and eight Turkish references returned empty. Six were empty in both sources. At position 185 both questions ask for the airport code and name in Anthony. The two city fields have the same spelling and a trailing ASCII space. The Spanish query uses the unpadded literal and returns no row. The Turkish query includes the space and returns the airport code `ANY`. Adding the one space to the Spanish literal recovers the same row on the original file. An output that corrected this literal would disagree with the original empty reference under execution scoring. [Exact inputs and one-literal replay](../results/structure/localized-reference-cases.json)

The source changes at position 247. Both references look for flights departing from `APG`. The Spanish source stores a leading space before that code and returns no row. The Turkish source stores the unpadded code and returns eleven rows. Both ends of every one of the 1,200 Spanish flight rows have a leading space. Removing leading spaces from just those two columns reproduces the Turkish keyed flight rows. In a disposable in-memory Spanish copy, this one source change makes 20 previously empty references nonempty and two previously nonempty references empty. It also recovers the same eleven APG flight numbers. The scored reference files retain their original bytes. [Source bytes, match and all 80 replay classifications](../results/structure/localized-reference-cases.json)

## The same cars and a different projected value

Position 97 asks for car models lighter than average. Both editions select the same 230 vehicle IDs with the same weights. The Spanish query projects `car_names.Model` and returns 28 distinct values. The Turkish query projects `araba_isimleri.model_ismi` and returns 178. Those Turkish values match `car_names.Make` for all 230 Spanish IDs. One row illustrates the distinction between `toyota` and `toyota corona mark ii`. The source and reference choices can therefore change the expected result even with the same qualifying records. [Projection checks on the two original files](../results/structure/localized-reference-cases.json)

## What survives each scoring rule

The pinned evaluators were checked on the original SQL and one small alteration per case. The Spanish structural evaluator accepts the padded `Anthony` literal even though the row now differs from the original expected empty result. Adding `SELECT DISTINCT` to the Turkish car query preserves every distinct tuple and removes 52 repeated rows. The primary set score accepts it and the author’s ordered score rejects it. The equivalent Spanish change removes 202 repetitions and passes both rules. These examples show what each evaluator rewards on the actual source editions. [Exact tests and evaluator pins](../results/structure/sql-scorer-replays.json)

| Reference variant | Original to edited rows | Unordered match | Author match |
| --- | ---: | --- | --- |
| Spanish Anthony, one space added | 0 → 1 | No | Yes |
| Spanish cars, DISTINCT added | 230 → 28 | Yes | Yes |
| Turkish cars, DISTINCT added | 230 → 178 | Yes | No |

These are source and scoring diagnostics. Report the paired effects within each frozen edition and retain the original registered scores. Empty outputs, duplicate-bearing outputs and explicit ordering are useful descriptive strata for interpreting any disagreement between execution and author metrics. The 156 matched English and Spanish questions isolate a narrower change in wording because their databases and reference SQL are shared. [Registered case selection](full-cohort-explanation-protocol.md) · [Matched language design](full-local-study.md)

### Table aliases can hide correct execution from the structural scorer

The pinned MultiSpider author parser collects explicit `AS` aliases before parsing table units. It can then treat an implicit alias as a table token. The Spanish references that use at least one endpoint absent from the Turkish schema contain 118 questions. Each arm has 73 correct SQLite results and zero author matches. Of 236 submissions, only one originally parses. Dropping redundant `main.` from case 404 reveals a second lookup failure on `t`. Making both repairs preserves the two rows in their original order and recovers structural credit. Independent execution checked all existing orders and repeated rows from 235 runnable predictions through the original syntax and its three variants. [Source-defined group and matched rows](../results/multispider/source-key-parser-audit.json) · [Author comparison after parsing](https://github.com/longxudou/multispider/blob/312228b68ae6b35a033b5ffc967e3022b6076d16/third_party/spider/evaluation.py#L618-L637)

Case 786 separates successful parsing from correctness. Explicit aliases let both predictions pass structural scoring. The submitted literals include `Asia`, `Chinese` and `T`. SQLite returns 359 distinct city names. The published reference uses lowercase values and returns no rows. The author comparator masks the values, and the original primary score compares the original result sets. [Both submissions after the alias edit](../results/multispider/source-key-parser-audit.json)

The reference-only labels were recorded before paired scores. A label marks a source position that returns zero rows, repeats a tuple, or explicitly orders at least two distinct tuples. A position can have more than one label. These labels support a descriptive score comparison alongside the original assigned result and the registered case panel. [Exact source positions](../results/structure/sql-reference-strata.json)

The matched wording subset has eight questions from each of nineteen databases and four from Real Estate Properties. World contributes 120 of the 1,034 Spanish assignments and eight of the 156 matched positions. The author's structural classifier labels those 156 queries as 33 easy, 72 medium, 29 hard and 22 extra hard. The comparison uses the same question positions for both languages. These weights describe the registered subset, while the full Spanish rate keeps the original edition's database mix. [Matched source hashes and per-database counts](../results/structure/paired-language-cohort.json)

## Reproduce the reference checks

Verify the reference-file and SQLite digests first. Run the authors' SQL using the study's read-only SQLite executor with `ordered=True`. Use the legacy BIRD decoder on BIRD and the reversible evaluator decoder on MultiSpider and TURSpider. Count an output as duplicate-bearing when `len(rows) > len(set(rows))`. The outer-order count retains queries with an explicit outer `ORDER BY` and at least two distinct tuples. The structural tags were read with SQLGlot 30.17.0 in the SQLite dialect. [SQLite executor](../aobench/sqlite.py) · [Source hashes and row-shape counts](../results/structure/sql-reference-shape.json)

For the flight perturbation, open the pinned Spanish file read-only and copy it to a process-local SQLite memory database. Remove leading ASCII spaces from `flights.SourceAirport` and `flights.DestAirport` in the copy, then execute the same 80 reference queries. Count each result before and after the change as empty or nonempty. For the car case, record the vehicle key and weight alongside the two projected values and match by vehicle key. Both checks use the original reference positions recorded in the source audit. [Replay coordinates and expected classifications](../results/structure/localized-reference-cases.json)
