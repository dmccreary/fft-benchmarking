# Zensical Migration TODO

Written during the MkDocs → Zensical migration (2026-12-01). Excluded from
the built site via `exclude_docs: **/TODO.md`, so this is author-only.

## Live feature regression: the "graph" plugin's network-graph viewer

`mkdocs.yml` has `plugins: - graph`, which loads the third-party
`mkdocs-network-graph-plugin` (pip package `mkdocs-network-graph-plugin`,
entry point `graph`). Under **MkDocs**, this plugin adds a real, site-wide
UI feature: a "graph" button in the page header that opens a modal showing
the whole site's nav as an interactive D3.js network graph. It works by:

- injecting `js/graph.js` + `css/graph.css` + `https://d3js.org/d3.v7.min.js`
  into every page,
- writing a generated `graph/graph.json` (built from the live nav/file
  collection) into the site directory on every build,
- injecting a small inline `<script>window.graph_options = ...</script>`
  into every page.

**Zensical does not run third-party MkDocs plugins at all** (confirmed:
`zensical build` here completes with no error, but produces no graph
button, no `graph/graph.json`, and none of the injected JS/CSS). This is
not cosmetic — it is a real feature that is present on the MkDocs-built
site today and will silently disappear from the Zensical-built (production)
site with no error or warning anywhere in the build.

This is unrelated to the social-preview `hooks:`/`overrides/main.html` work
in this same migration — `social_override.py` only touched `og:image`/
`twitter:image` meta tags and has already been fully ported and verified.
The graph plugin is a different, separate feature with no Jinja-template
equivalent (it needs a generated JSON file + a header button + modal JS/CSS,
none of which a template override can produce).

**Left as-is for this migration** (`plugins: - graph` kept in `mkdocs.yml` --
harmless under both builders since Zensical just ignores it) pending the
author's own decision:

1. Accept the gap -- the graph/network-viewer feature only exists when
   previewed locally with `mkdocs serve`/`mkdocs build`, never on the
   deployed (Zensical-built) site. Since this book already deploys via
   Zensical in CI, that means **the feature has likely never actually
   appeared on the live site**, even before this migration -- worth
   checking the current live site to confirm whether this is a regression
   at all or a pre-existing, never-live feature.
2. Remove the `graph` plugin entirely, since it may never have worked in
   production.
3. Reimplement a Zensical-native equivalent (e.g. a page-level MicroSim like
   `sims/graph-viewer/` already does for the learning-graph concept map, but
   driving it from the site's own nav/page structure instead).

## Other genuine pre-existing gaps found during the audit (not fabricated)

- **1 missing MicroSim screenshot:** `docs/sims/butterfly-shares-computation/`
  has `image: sims/butterfly-shares-computation/butterfly-shares-computation.png`
  in its frontmatter, but no such file was ever generated in that directory
  (only `.js`/`main.html`/`metadata.json` exist). Flagged, not fabricated.
- **21 `mkdocs build --strict` warnings / 7 `zensical build -s` warnings**
  (the two builders check `.md`-style links differently -- Zensical only
  flags links that look like page references) are all genuine, pre-existing
  links from `docs/appendices/benchmark-comparison/index.md` and
  `docs/instructors-guide/plans/*.md` into `src/fft-benchmark/...`,
  `src/kits/...`, and `arm-programming-guide/*.pdf` -- real files that exist
  in the repo but outside `docs_dir`, so neither builder can resolve them as
  pages. These are intentional "see the implementation/results" references
  from the instructor's guide into the project's source tree, not broken
  links to fix. Left as-is; neither builder passes clean on strict mode for
  this reason, same as several other already-migrated fleet repos.
- **`docs/parts/index.md`** (newly added to `nav:` by this migration -- see
  below) has two pre-existing, unrelated markdown bugs: the "Raspberry Pi
  Pico 2" link has empty link text (`[](url)`, renders as a blank link), and
  the "22-Gauge Solid Core Hookup Wire" entry is `[]` with no URL at all.
  Not fixed as part of this migration (not a Zensical issue, and the missing
  URL isn't something to invent).

## Nav additions made during this migration (mechanical, not new content)

Two real, fully-built pages existed on disk but were never added to `nav:`.
Both are genuine reader content, not scratch files, so they were added
rather than just flagged:

- `docs/parts/index.md` -> added under "Hands-On Labs" as "List of Parts".
- `docs/learning-graph/glossary-quality-report.md` -> added under
  "Learning Graph" as "Glossary Quality Report" (same pattern as the
  existing FAQ/Quiz quality-report nav entries).

Left **out** of `nav:` deliberately (judgment calls, not oversights):

- `docs/instructors-guide/purchasing-parts.md` -- its own content says
  "This page has moved" and points at the real Purchasing Guide
  (`learning-graph/teachers-guide/index.md#purchasing-guide`); adding a
  page that says it moved to the sidebar nav would be misleading.
- `docs/learning-graph/LEARNING-GRAPH-SUMMARY.md`,
  `docs/learning-graph/course-concepts-v1.md`,
  `docs/learning-graph/quality-assessment.md` -- undated-looking, no
  frontmatter, read as the generator's own internal working notes
  (superseded by the real nav-linked `concept-list.md`,
  `course-description-assessment.md`, `quality-metrics.md`), not
  reader-facing content.
- `docs/learning-graph/teachers-guide/pico-2-w-image-description.md` -- a
  deliberate author-only scratch note (it says "Delete this note once the
  image exists"), already linked from the real nav page
  `learning-graph/teachers-guide/index.md`, so it's reachable but
  intentionally not a nav entry of its own.
- `docs/img/mascot/character-sheet.md` -- design-reference doc for the
  mascot, already linked from the real nav page
  `learning-graph/mascot-test.md`; most other already-migrated fleet books
  exclude this file from the build entirely via `exclude_docs`, but doing
  that here would break that live link, so it was left in the build and out
  of `exclude_docs` and out of `nav:` (same reachable-but-unlisted pattern
  as the teachers-guide note above).
