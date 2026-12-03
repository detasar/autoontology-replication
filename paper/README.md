# Paper and supplementary evidence

[Preprint PDF](preprint.pdf) · [Supplement PDF](supplement.pdf) · [LaTeX submission archive](arxiv-source.zip) · [Figures and source records](../media/figures/README.md) · [Article cover](../media/editorial/article-cover.png)

The paper begins with what the library builds and how each comparison changes the path to an answer. The supplement documents cohorts, source support, grading and replay results. Its first page links directly to the technical sections. [Local language-study design](../research/full-local-study.md) · [Agent-controlled BEAM protocol](../research/agentic-beam-protocol.md)

## Compile the documents

From this directory, use TeX Live and `latexmk`.

```sh
paper_build_dir="$(mktemp -d)"
latexmk -pdf -interaction=nonstopmode -halt-on-error \
  -outdir="$paper_build_dir" preprint.tex supplement.tex
printf '%s\n' "$paper_build_dir"
```

The submission archive includes the main TeX file, preamble, bibliography, built reference list, vector figures and a copy of the supplement in `anc/`. Extract it into a fresh directory and compile `preprint.tex` with PDFLaTeX. [arXiv LaTeX submission guide](https://info.arxiv.org/help/submit_tex.html)

## Recreate the figures

Run these commands from the repository root with Python and Matplotlib 3.11.1. Each script reads the frozen summaries, source-linked paraphrases or registered study parameters.

```sh
python analysis/render-reader-facing-figures.py
python analysis/render-evidence-figures.py . media/figures
python analysis/render-ontology-research-figures.py
python analysis/render-ama-research-figures.py
python analysis/render-study-mechanics.py
python analysis/render-beam-navigation-coverage.py . media/figures
python analysis/render-beam-date-distances.py . media/figures
python analysis/render-beam-hybrid-routes.py . media/figures
python analysis/render-beam-single-anchor.py
python analysis/render-beam-relation-paths.py
python analysis/render-beam-repair-evidence.py . media/figures
python analysis/render-beam-ability-concentration.py . media/figures
python analysis/render-agentic-beam-outcomes.py results/beam/agentic/summary.json \
  results/beam/agentic/effort.json media/figures
python analysis/render-agentic-beam-source-routes.py
python analysis/render-agentic-beam-link-gains.py results/beam/agentic/operations-score-strata.json \
  media/figures/agentic-beam-link-gains
python analysis/render-agentic-beam-stop-traces.py results/beam/agentic/source-stop-timelines.json \
  media/figures/agentic-beam-stop-traces
python analysis/render-agentic-beam-cases.py results/beam/agentic/source-stop-cases.json \
  media/figures/agentic-beam-search-cases
python analysis/render-turspider-outcomes.py . media/figures
python analysis/render-turspider-workload.py . media/figures
```

The README overview uses the built-in GPT Image workflow. [Exact prompts and design references](../media/figures/experimental-design-generation.md)

The two TURSpider observation-grain panels use the registered SQLite sources, saved averages and read-only replays. The exact queries and returned counts travel with the figure. [Two source-bound calculations](../results/turspider/case-grain.json)

[The source record for each figure](../media/figures/README.md)
