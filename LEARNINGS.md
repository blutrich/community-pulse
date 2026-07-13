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

## Hardening (a shared, single-file dashboard is a small attack/breakage surface)

8. **A member's display name is attacker-controlled text, and the dashboard gets shared.**
   Names flow into a `<script>` JSON blob (`const members=[...]`) and into HTML. `json.dumps` does
   not escape `<` or `/`, so anyone in the group can set their WhatsApp name to
   `</script><script>…</script>` and get script execution in a dashboard a manager forwards to a
   client or shows in a lecture - stored XSS. The generator now routes every in-`<script>` blob
   through a `sj()` helper that escapes `<`, `>`, `&`, and the U+2028/U+2029 line separators, and
   every HTML interpolation of a name through `esc()`. (`--anonymize` also neutralizes it, but the
   default path must be safe.)
   **Rule: treat every value that originates in the chat as hostile. Escape for the exact context -
   `<` inside `<script>`, `&lt;` inside HTML - never trust `json.dumps` alone in a script tag.**

   The first attempt at this fix was incomplete and worth remembering *why*. Escaping `<` to
   `<` in the JS **source** (so `</script>` can't break out) is necessary but NOT sufficient:
   the browser's JS parser decodes `<` back to a real `<` when it builds the string in memory,
   and the members table (`<td>${m[0]}</td>`) and tie-map panel then write that name into
   `innerHTML`. A `<script>` inserted via `innerHTML` doesn't run - which is exactly why a test
   using a `<script>` payload passed while the app stayed vulnerable - but `<img src=x onerror=…>`
   and `<svg onload=…>` **do** fire. Proven live: a member named `<img src=x onerror=document.title=8>`
   changed the tab title on load. The real fix is a client-side `esc()` wrapping every user field at
   the `innerHTML` sink; the server-side `sj()` stays only as defense-in-depth for the source blob.
   **Rule: escaping has two stages here - once when the data enters the `<script>` source, and
   again when JS writes it into the DOM. The sink is what actually protects you. And test XSS with
   an `onerror`/`onload` payload, never `<script>` - the latter is the one payload innerHTML ignores.**

9. **A `str.replace()` that finds nothing fails silently - the worst kind for a templated file.**
   Localization and the count-patching both work by replacing known literals in the base64
   template. If that template is ever re-encoded and a literal shifts by one character, `.replace()`
   is a no-op, no error is raised, and the dashboard silently regresses (English falling back to
   Hebrew, or a count never getting patched) - the exact failure mode of bugs #6 and #7, reborn as
   a maintenance trap. The passes now go through `apply_repl()`, which warns to stderr when an
   expected string is absent.
   **Rule: when correctness depends on a literal matching, assert the match. A find-and-replace
   over generated content should fail loud, not quiet.**

10. **Lock the fixes in with a smoke test, or they rot.** `tests/test_dashboard_smoke.py` builds
    both bundled sample exports and asserts the language/direction, that counts are dynamic (not
    frozen, and different between the two groups), and that an injected `</script>` name cannot
    break out. It needs no external data and runs in ~2s. Every bug above would have been caught by
    it. **Rule: the cheapest guard against a regression you already fixed once is a test that
    reproduces it.**

## What the generator keeps deterministic vs. derived

- **Deterministic (straight from the parser/network):** every KPI, all four charts, the heatmap,
  the members table, and the entire tie map (nodes, edges, clusters, sizes, at-risk rings).
- **Auto-derived narrative (good default, LLM can sharpen):** bottom line, champions, at-risk
  detail, top question askers, unanswered list, sparks, and the three weekly actions.

## Result

`scripts/build_dashboard.py CHAT.txt --out dashboard.html` reproduces the hand-built site in one
command: a single self-contained HTML file, no dependencies beyond `networkx` for the layout,
that renders in any browser online or offline.
