# Experimental design overview

The overview illustrates where the two paths diverge in each comparison. The input and evaluation are shared. The two self-loops in the bottom lane show that the agent chooses where to search next and when to answer. The paper's vector figure gives the matching and grading details. [Experimental design](study-paired-design.pdf) · [Registered comparisons](../../research/questions.md)

Codex's built-in GPT Image generated the illustration. The second pass moved the graph into the treatment path, added the shared vector gate and marked all four common navigation candidates as unopened. The final pass made original-passage access common to both navigation paths and named the evidence-at-stop audit alongside quality and effort. The final image was checked against the three designs and inspected at its native size and at 800 pixels wide.

The shared-source layout follows a convention used in explicit context experiments. Small, concrete source examples introduce the task before the comparison branches. [Liu et al., Figure 3](https://aclanthology.org/2024.tacl-1.9.pdf#page=4) · [WILDS, Figure 1](https://proceedings.mlr.press/v139/koh21a/koh21a.pdf#page=1)

<details>
<summary>Generation prompts</summary>

First pass

~~~text
Create a single high-end scientific study-design illustration, landscape with generous whitespace, for the opening of a public GitHub research repository. The topic is an independent paired test of a tool that organizes databases and histories for language models. Give it the restraint, editorial authority, open spacing, and typography of a superbly art-directed scientific paper. Build one composition, not a series of dark app cards. Warm white paper, near-black indigo text, subtle warm-gray rules, restrained deep petrol for the Auto Ontology routes and softer ochre for the conventional routes. Use small precisely structured illustrative glyphs only where they explain the ideas: a sample three-column SQL table, a strip of conversation turns leading to a few graph nodes, and a forked path with three nodes reaching a finish. Flat crisp geometry, no shadows or gradients, no decorative nodes, no logos or imitation of a specific publisher. Keep font size mobile-readable, preferably one line per label. Make all arrows local and unambiguous. Render all and only the following English labels, with exact spelling, grouped as specified.

Top heading: "How the study compares search"
Three clearly separated horizontal rows, left to right, with a slim row label at far left, shared input as the next stop, two arms stacked in the center, scored output at far right. Branch once from shared input to the two arms and rejoin once at the output. Both routes get equal visual weight.
Row A: left "Database questions"; input "Same question and database"; first arm "Schema tools"; second arm "Schema tools + compiled catalog"; right "Execute the SQL". Small dataset line under the row label: "BIRD · MultiSpider · TURSpider".
Row B: left "Fixed-reader memory"; input "Same question and history"; first arm "Vector retrieval"; second arm "Graph retrieval + vector fill"; right "Grade the answer". Small dataset line under the row label: "BEAM · AMA-Bench".
Row C: left "Agent-led memory"; input "Same four starting passages"; first arm "Search and open passages"; second arm "Also follow graph edges"; right "Grade the answer and count steps". Small dataset line under the row label: "BEAM". In this row use two subtle local self-loop arrows, one for each arm, between the route text and output. A single shared caption in the row reads "Agent decides when to stop".
No other title, captions, labels, numbers, legends, or text. Do not copy any image or recognizable brand. Prioritize scientific legibility and the exact information hierarchy.
~~~

Revised pass

~~~text
Create a revised final version of this editorial scientific diagram. Keep the wide on-cream journal-design quality, the lively ochre/petrol contrast, the three horizontal lanes and generous whitespace. Give the flowchart compact header, crisp dark ink and highly legible large type. Correct the science and simplify copy as follows. There must be just one shared input per lane. The arrows from it fork into two colored alternatives, then merge into the outcome. Replace all free-floating middle-left icons. Put a tiny SQL table icon inside the lane A shared input; put only a tiny chronological strip of 3 speech boxes inside the lane B shared input with NO GRAPH there; put a tiny fan of 4 document rectangles inside lane C shared input with no branching arrows there. Put a tiny line-drawn graph icon only inside the teal graph paths if room. Both loop arrows in lane C should be small self-loops entirely INSIDE their colored arm boxes, with a separate clear exit from each box to the single evaluation box. Draw no other loops. Keep headings and datasets anchored at left. The complete verbatim English text is below. Use minimal black serif typography only for title and row names, readable humanist sans serif for all workflow labels. Let labels stay one line when they fit.

Title “How the study compares search”

Lane A far left “Database questions”, next line “BIRD · MultiSpider · TURSpider”. Shared input “Same question and database”. Ochre “Physical schema tools”. Teal “Same tools + ontology catalog”. Outcome “Compare SQL results”.

Lane B far left “Fixed-reader memory”, next line “BEAM · AMA-Bench”. Shared input “Same history and initial vector hit”. Ochre “Select passages by similarity”. Teal “Graph passages + similarity to fill”. Outcome “Same reader and blind grading”.

Lane C far left “Agent-led memory”, next line “BEAM”. Shared input “Same four unopened candidates”. Ochre “Search and open passages”. Teal “Search nodes and follow links”. Outcome “Grade answers and count steps”. One short shared subline “Agents decide when to stop” under both colored lanes.

No extra labels, invented values, logos, heavy frames, photographic mockup, or off-grid decoration. Do not mix the three lanes. Make the actual user-facing image feel polished and visually distinctive yet truthful when read at 800 pixels wide.
~~~

Final pass

~~~text
Make a precise editorial correction to this final study design diagram. Preserve the generous landscape layout, warm white paper, black serif heading, colors, illustrations, and three-row structure. Keep the two separate curved returns within the colored paths in the last row. Preserve all exact text from the first two rows and the heading. Only edit the last row's route and outcome labels, with enough font size to read on GitHub:
- First colored route: “Search passage vectors” (replace “Search and open passages”).
- Second colored route: “Search nodes and follow links” (unchanged).
- The common caption beneath BOTH colored routes must be “Both open original passages and choose when to stop” (replace “Agents decide when to stop”). Leave room for it on one line or center it on two clear lines.
- The evaluation box at right must say “Answer quality” then “Evidence at stop” then “Search effort” on three lines (replace “Grade answers and count steps”). Increase the box height if needed without altering any other lane.
- Shared input still says “Same four unopened candidates”. 
Keep the flow from input to alternatives and alternatives to evaluation with no other arrows, exact English, no added text. Return a flat, beautifully typeset scientific image.
~~~

</details>
