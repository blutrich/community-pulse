# Build learnings — turning the Community Pulse report into an interactive site

Notes captured while building the first full interactive dashboard from a real export
(SHEVET | Community First: 655 messages, 74 members, 85 days). These shaped `build_dashboard.py`.

## What broke, and the rule that came out of it

1. **CDN charting libraries don't load in every viewer.**
   The first version used Chart.js from a CDN. In embedded/preview webviews the CDN never
   loaded, so every chart silently rendered blank ("the hours seem broken").
   **Rule: no external `<script src>`. All charts are hand-rolled inline SVG.**

2. **`<canvas>` needs JS + a measured container at the right moment.**
   The first tie map was canvas + a force simulation. It stayed blank because the canvas was
   sized from `clientWidth` while its tab was still `display:none` (zero width), and because a
   canvas draws nothing until JS runs successfully.
   **Rule: the map is inline `<svg>` with a pre-computed layout. It renders as markup even if
   JS never runs; JS only adds interactivity on top.**

3. **Force layouts settle into hairballs.**
   A raw spring layout put every node on top of its neighbors.
   **Rule: run the spring layout, then a deterministic overlap-removal pass (push any two nodes
   closer than r1+r2+margin apart) so labels are readable. ~30px min gap works well.**

4. **Labels over a dense graph are unreadable without a halo.**
   **Rule: draw label text with a white stroke under the fill (`paint-order:stroke`).**

5. **Interactivity has to degrade gracefully.**
   Every enhancement (drag, zoom/pan, hover-highlight, search, tie-strength slider, cluster
   mute, detail panel) is wired in one guarded IIFE that no-ops if the SVG is absent. The static
   picture is always correct first; interactivity is additive.

6. **A template frozen from one real export smuggles that export's numbers into every run.**
   The first template was lifted from the hand-built SHEVET site, so five chrome labels ("Members
   (74)", "all 74 members", "10 regulars silent 14+ days", "16 of 100 unanswered") were baked in
   as literals. The data underneath was correct per-export, but those five labels stayed at
   SHEVET's numbers for any other group - a 30-member community still read "74". The data being
   right hides the bug, because everything *looks* computed.
   **Rule: every number that appears in the static chrome must be a `__PLACEHOLDER__` filled from
   the metrics, never a literal. If a label states a count, grep the template for that digit before
   shipping.**

   A subtler variant surfaced only on a 216-member export: the "N regulars silent 14+ days" label
   was fed `len(at_risk_members)`, but the parser caps that list at the top 10 for display, so the
   label read "10" for every large group (and happened to read "10" on SHEVET too, hiding it). A
   display cap is not a total. The parser now also returns `at_risk_total`, and the label uses that.
   **Rule: never derive a headline count from a list that was truncated for display — expose the
   real total separately.**

7. **A generator authored in one language quietly ignores the report's language rule.**
   The whole UI - tab names, KPI labels, table headers, the narrative sentences, even the heatmap
   day names in the JS - was hardcoded Hebrew + `dir="rtl"`. An English chat produced English data
   wrapped in a right-to-left Hebrew frame, contradicting Step 3 ("report in the language of the
   chat"). The fix: detect the chat's language (Hebrew-vs-Latin character ratio), keep Hebrew as
   the authored default (so the Hebrew output stays byte-identical), and translate the chrome +
   narrative + JS strings for English via a single localization pass, with a `--lang` override.
   **Rule: if the report is localized, the dashboard has to be too - the chrome is content, not
   decoration.**

## What the generator keeps deterministic vs. derived

- **Deterministic (straight from the parser/network):** every KPI, all four charts, the heatmap,
  the members table, and the entire tie map (nodes, edges, clusters, sizes, at-risk rings).
- **Auto-derived narrative (good default, LLM can sharpen):** bottom line, champions, at-risk
  detail, top question askers, unanswered list, sparks, and the three weekly actions.

## Result

`scripts/build_dashboard.py CHAT.txt --out dashboard.html` reproduces the hand-built site in one
command: a single self-contained HTML file, no dependencies beyond `networkx` for the layout,
that renders in any browser online or offline.
