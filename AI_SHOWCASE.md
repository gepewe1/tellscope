# AI Showcase — How AI + JetBrains Built TellScope

*Bonus Prize entry: Best AI-Powered Workflow Story — Cloud9 × JetBrains:
Sky's The Limit Hackathon 2026.*

## The workflow in one paragraph

TellScope was built by pairing an AI coding agent with the JetBrains
toolchain: the agent designed and wrote the data pipeline and web app,
while the human role was direction and judgement — which category, which
blueprints, which insights a coach would actually pay attention to, and
the approval gates (data processing, accounts, submission) that stayed
human. The result runs on real aggregates from the official GRID starter
data: 52 series, 12,985 charted ability casts, 310 team/map/side/ability
layers.

## Where AI measurably accelerated the build

1. **Schema archaeology.** The GRID starter data ships as zstd-compressed
   JSONL event feeds with a merge-partial-states contract. The agent wrote
   a `--probe` mode for the pipeline that histograms event types and dumps
   the ability supplement's field names from a single series, turning
   "read the whole telemetry corpus" into a five-minute confirmation step
   before the full streaming run.
2. **Map geometry calibration.** Converting in-game world coordinates into
   minimap space requires a per-map transform. The agent sourced the
   transforms and callout coordinates from valorant-api.com and verified
   the axis convention against known callouts, so heatmaps land on the
   zones coaches actually name.
3. **Insight language.** The anti-strat cards are generated, not
   hand-written per team: templates keyed to the top hotspot, its
   percentage, sample size and the ability's known counters, edited for
   coach-speak. Every generated claim carries its evidence (matches /
   rounds / casts).
4. **Relentless verification.** Every build step shipped with an executable
   check — HTTP smoke tests of the static app, integrity assertions on the
   aggregates (hotspot percentages sum to 100 in all 310 layers, all
   density bins inside map space), and syntax gates on both the Python
   pipeline and the JavaScript renderer. The same audit habit caught a
   real labelling issue before submission: Operator timing buckets were
   measured from the round-start event, which fires at buy-phase start,
   so the opening-20s bucket was structurally empty. A probe of the raw
   feed found the barrier-drop event (`round-ended-freezetime`); the
   buckets were re-based to it, the full pipeline re-run, and every
   non-timing aggregate verified byte-identical — the proxy is stated,
   not hidden, and now the aggression number is real.

## The JetBrains side

PyCharm and WebStorm are installed and licensed with the hackathon's
All Products Pack + AI Ultimate codes. The project was opened, trusted
and indexed in **PyCharm** on 22 Dec 2026; the committed `.idea/` folder
is that project's own configuration.

- **PyCharm** — project home: pipeline (`tools/`) schema probing and
  aggregate build, plus inspection of the app renderer and filter logic.
- **WebStorm** — installed under the same licence for the `app/` side.
- `.idea/` is committed to the repository as the hackathon's submission
  guidance encourages — the workflow evidence in the repo, not just in
  this story.

## What we would tell other entrants

Treat the AI agent like a very fast junior engineer with perfect recall of
the docs and no taste: give it the official README and rules as ground
truth, make it prove every claim with a runnable check, keep the product
decisions — the ones judges score under Quality of the Idea and Potential
Impact — human, and audit your own marketing copy against the shipped
data before you submit.
