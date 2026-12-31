# snap-qc-sim

**Interactive tool: https://policyengine.org/us/snap-payment-error-simulator** — pick a state, adjust
audit volume and simplification options, watch the measured-rate
distribution and the cost-share bill respond. States whose encoded benefit
computation is verified case-by-case against the FY 2024 QC file (CO, NY,
CA, AZ, GA, MD, TX — every replayable review exact; exclusions are
enumerated program-structure classes) carry a verification badge.

Monte Carlo simulation of SNAP payment error rates: given a state's USDA
Quality Control sample, simulate the distribution of its **measured** payment
error rate — and therefore its 7 USC 2013(a)(2) cost-share tier and dollars —
under two kinds of state choice:

- **audit volume**: the QC sample size (states may voluntarily review more
  cases than the federal minimum);
- **policy simplification options** that standardize away whole error
  categories: the standard medical deduction, standard self-employment
  deduction, heat-and-eat, and broad-based categorical eligibility.

From FY 2030, which begins October 1, 2029, a state's payment error rate sets
its share of SNAP benefit costs (0% below a 6% rate, 5% from 6–8, 10% from
8–10, 15% at or above 10). Each year uses the rate from three years earlier,
so the FY 2027 rate sets the first share. Small rate movements near a boundary
are therefore worth roughly 5% of a state's annual issuance — tens of millions
of dollars for mid-sized states — and sampling noise alone materially affects
tier assignment. The simulator uses FY 2025 rates, the latest published, in
place of FY 2027's.

## What v0.1 finds (FY 2024 file, all 53 jurisdictions)

- **Tier assignment is noisy.** Several states' tiers are near coin flips
  under QC sampling variation (Colorado: official FY 2024 rate 9.97%, 0.03
  points below the 10% rate where the 15% cost share begins, with a
  ±0.9-point sampling SD; its FY 2025 rate, 10.09%, is above it).
- **Simplification options carry large expected values** where they can move
  a state across a boundary: about $609M/yr in combined expected state
  cost-share reduction nationally at 50% category-suppression effectiveness
  (reproducible via `examples/all_states.py`).
- **The audit-volume effect is two-sided.** More audits shrink variance
  around the state's underlying rate: that lowers expected cost share for
  states just below a boundary and raises it for states just above one,
  while reducing the variance of the bill in both cases.

Numbers above are FY 2024-sample estimates with the caveats below; treat
them as illustrative magnitudes, not forecasts.

## Method

The state's QC public-use sample supplies the error process (which cases
carry errors above the official threshold, their dollar sizes, and their
finding-element categories). Scenarios re-draw QC-style samples of the
chosen size and recompute the weighted measured rate, centered on the
official published rate. Policy levers suppress the error contribution of
the element categories they standardize away, at a chosen effectiveness.

```python
from snap_qc_sim import load_cases, load_official_rates, simulate, summarize, LEVERS

cases = load_cases("qc_pub_fy2024.csv")["CO"]
official = load_official_rates("snap-fy24QC-PER.pdf")["CO"]
rates = simulate(cases, official, extra_audits=500,
                 suppressed=LEVERS["smd"], effectiveness=0.5)
summarize(rates, issuance=1.27e9)
```

Data: the [SNAP QC public-use files](https://snapqcdata.net/datafiles) and
FNS's published payment error rate tables.

## Caveats

- Lever *effectiveness* is a scenario dial, not a causal estimate;
  states adopt options endogenously and standardization suppresses
  categories only partially in practice.
- The underlying error process is held fixed: no behavioral response and no
  corrective-feedback channel from auditing more cases.
- Case bootstrap approximates the stratified monthly QC design; official
  rates embed FNS adjustments (federal re-review integration and related
  corrections, per the FY 2024 technical documentation) that this model
  applies only as a level.
- Element attribution is single-shot (a case's error is split evenly across
  its finding elements).
- The QC sample is designed for national estimates; within-state dollar
  levels carry wide uncertainty. Shares and comparative statics are more
  robust than levels.

## Roadmap

The lever mechanism in v0.1 is an accounting bound. The v2 design —
a case-level error model trained on policy-affected intermediate
variables (documentation and verification burdens) that the rules engine
recomputes under alternative policies — is specified in
[docs/v2-error-model.md](docs/v2-error-model.md).

- Caseload-based v2: state caseloads from calibrated survey microdata aged
  to FY 2026–28, benefits repriced under changed rules by
  [PolicyEngine](https://github.com/PolicyEngine/policyengine-us) /
  [Axiom](https://github.com/TheAxiomFoundation/rulespec-us) rules
  (so options change benefits, not only error categories), with
  characteristic-based error models.
- Record-realism scoring of QC households against calibrated microdata.
- Stratified sampling design; per-lever empirical effectiveness estimates.

Grew out of open collaboration with Eric Giannella's
[snap_qc](https://github.com/giannella/snap_qc) error-modeling work and Ben
Molin's [SNAP Screener QC analysis](https://www.snapscreener.com/blog/qc-data).

## License

Apache-2.0

## Reproducing the paper

1. Clone the QC data repository (training files are tracked there) and
   fetch the FY 2024 CSV and official rate table:

   ```bash
   git clone https://github.com/giannella/snap_qc ~/snap_qc
   export SNAP_QC_SAV_DIR=~/snap_qc/qc_data
   # FY 2024 public-use CSV and PER PDF from https://snapqcdata.net/datafiles
   # and https://www.fns.usda.gov/snap/qc/per
   export SNAP_QC_CSV=/path/to/qc_pub_fy2024.csv
   export SNAP_QC_PER=/path/to/snap-fy24QC-PER.pdf
   ```

2. Run the deterministic analysis pipeline (Python 3.14, pinned in
   `.python-version`; ~15–20 minutes; two runs are byte-identical):

   ```bash
   uv run --frozen --extra analysis python analysis/run_all.py
   ```

3. Rebuild the app data and the paper's simulation artifact
   (`pdftotext` from poppler required):

   ```bash
   uv run --frozen --extra analysis python scripts_build_data.py "$SNAP_QC_CSV" "$SNAP_QC_PER"
   uv run --frozen --extra analysis python examples/all_states.py "$SNAP_QC_CSV" "$SNAP_QC_PER"
   ```

4. Tests and manuscript:

   ```bash
   uv run --frozen --extra dev --extra analysis pytest -q
   cd paper && quarto render index.qmd
   ```

## Replication package for the migrations paper

The migrations paper (`paper-causal/`, served at
[/paper-migrations](https://policyengine.org/us/snap-payment-error-simulator/paper-migrations/))
develops in this repository; journals get a scoped citation object instead
of the whole monorepo. Export it from any tag or commit:

```bash
uv run python scripts/export_replication_package.py --ref v20260817 --verify
```

This extracts exactly the files the paper's reproduction section names —
manuscript, figures and generator, estimation scripts, frozen protocols,
committed artifacts, and the value-lock tests — from the pinned ref via
`git archive`, writes a `MANIFEST.json` of SHA-256 hashes, and produces a
deterministic zip under `dist/` (same ref, same bytes). `--verify` runs
the value-lock tests inside the exported package.

## Deploying

The site is the Vercel project `snap-qc-sim` (team `policy-engine`), and
policyengine.org serves the same deployment at
[/us/snap-payment-error-simulator](https://www.policyengine.org/us/snap-payment-error-simulator).
The project has no git integration, so merging does not deploy.
Production changes only through the Vercel CLI or dashboard. The steps
below deploy `app/public` from a fresh checkout of `main`; run them after
the PR that changes the site or either paper merges. They need the
Vercel CLI (logged in with access to `policy-engine`), Quarto 1.9.36 with
a TeX distribution (both papers also build PDFs with lualatex),
`pdftotext` from poppler, and Python 3.

When `app.js` or a data file it fetches changes, that PR should bump
`ASSET_V` in `app/public/app.js` and the matching `app.js?v=` in
`app/public/index.html`, so browsers drop the cached copy.

Each step's block ends by printing `step N OK`. If that line is missing,
something failed or a tool is not installed: stop there, and do not run the
next step.

1. **Start from a clean `main`.** From the main checkout, make a fresh
   worktree so nothing unmerged ships:

   ```bash
   git fetch origin &&
     git worktree add --detach ../snap-qc-sim-deploy origin/main &&
     cd ../snap-qc-sim-deploy &&
     echo "step 1 OK"
   ```

2. **Render both papers and sync their assets.** Each paper's HTML loads
   styles and scripts from a gitignored folder (`site_libs/` for the
   working paper, `index_files/` for the migrations paper), so a fresh
   checkout has neither and would serve both papers unstyled. The
   committed HTML and PDF are what ship; the renders supply only those
   folders. The block first checks each render against the committed
   file: the HTML must match byte for byte, and since each PDF render
   stamps its own creation time, the PDFs are compared by their text,
   which must not be empty. A difference means the PR that changed that
   paper did not commit its re-render, or Quarto is not 1.9.36: stop, and
   fix that in a PR. The block stops at the first failure and prints
   `step 2 OK` only when everything matches. The renders do not depend on
   where the checkout lives. `paper/_quarto.yml` renders only the
   article, and `paper-causal/` has no project file, so it renders
   standalone with `index_files/` beside `index.qmd`.

   ```bash
   same_text() {
     new=$(pdftotext "$1" -) && old=$(pdftotext "$2" -) &&
       [[ $new == *[[:alnum:]]* ]] && test "$new" = "$old"
   }
   test "$(quarto --version)" = 1.9.36 &&
     (cd paper && quarto render index.qmd) &&
     (cd paper-causal && quarto render index.qmd) &&
     cmp paper/out/index.html app/public/paper/web/index.html &&
     cmp paper-causal/index.html app/public/paper-migrations/web/index.html &&
     same_text paper/out/index.pdf app/public/paper/web/index.pdf &&
     same_text paper-causal/index.pdf app/public/paper-migrations/web/index.pdf &&
     rsync -a --delete paper/out/site_libs/ app/public/paper/web/site_libs/ &&
     rsync -a --delete paper-causal/index_files/ app/public/paper-migrations/web/index_files/ &&
     rm paper-causal/index.html paper-causal/index.pdf &&
     dirty=$(git status --porcelain) && test -z "$dirty" &&
     echo "step 2 OK"
   ```

3. **Deploy `app/public`.** Run this block from the deploy worktree's
   root. It fetches again, then refuses to deploy anything but a clean
   `origin/main` with both asset folders in place. If a PR merged since
   step 1, it stops: run step 5, then start again from step 1. A fresh
   worktree has neither folder, and step 2 syncs them only after every
   check passes.
   `app/public/vercel.json` holds the rewrites that serve the site and
   both papers under `/us/snap-payment-error-simulator`, plus the
   `/paper/index.pdf` alias. The project sets no root directory
   (`vercel project inspect` shows `.`), so the directory you deploy from
   is the root. A deploy from `app/`, which has no `vercel.json`, drops
   the rewrites. The policyengine.org path then 404s, as it did on
   2026-10-24. And because `index.html` sets
   `<base href="/us/snap-payment-error-simulator/">`, the vercel.app front
   page also loses its CSS, scripts and data. `.vercel/` is gitignored,
   so the block links each new checkout. `vercel link` also writes
   `app/public/.env.local`, holding a short-lived `VERCEL_OIDC_TOKEN`. It
   is gitignored, and the Vercel CLI never uploads it; step 4 checks
   that.

   ```bash
   git fetch origin &&
     head=$(git rev-parse HEAD) && test "$head" = "$(git rev-parse origin/main)" &&
     dirty=$(git status --porcelain) && test -z "$dirty" &&
     test -f app/public/paper/web/site_libs/quarto-html/quarto.js &&
     test -f app/public/paper-migrations/web/index_files/libs/quarto-html/quarto.js &&
     cd app/public &&
     vercel link --yes --project snap-qc-sim --scope policy-engine &&
     vercel deploy --prod &&
     echo "step 3 OK"
   ```

4. **Verify both hosts.** Run this from `app/public`, where step 3
   leaves the shell. It runs every check, starts the line of each one that
   fails with `FAILED`, and prints `step 4 OK` only when all pass.
   - Status codes: every page, the `/paper/index.pdf` alias and the two
     asset files should return 200; `/vercel.json` and `/.env.local` should
     return 404.
   - Content: six served files should be identical to this checkout, which
     step 3 found equal to `origin/main`. The status codes alone would also
     pass a stale deployment.
   - The manuscripts' files: every figure, stylesheet and script that
     either manuscript's HTML names in its own folder should return 200. Two
     kinds are left out: files that only a stylesheet names, and the scripts
     that the working paper loads from other hosts.
   - `scripts/check_paper_links.py` reads each paper page as
     policyengine.org serves it, takes the address of the embedded
     manuscript (the `iframe` `src`) and of the PDF link, resolves both
     against the page's address, as a browser does, and requests them. The
     checks above request the manuscripts where they should be, so they
     pass even when a page points somewhere else. Every line should start
     with 200, and the last should read `paper links OK`.

   ```bash
   (
     V=https://snap-qc-sim.vercel.app
     B=https://www.policyengine.org/us/snap-payment-error-simulator
     failed=0
     fail() { echo "FAILED $*"; failed=1; }
     want() {
       got=$(curl -s -o /dev/null -w "%{http_code}" "$2")
       if test "$got" = "$1"; then echo "$got $2"; else fail "$got $2"; fi
     }
     for url in "$V/" "$V/paper/" "$V/paper/web/index.pdf" \
       "$V/paper/index.pdf" "$V/paper-migrations/" \
       "$V/paper-migrations/web/index_files/libs/quarto-html/quarto.js" \
       "$B" "$B/paper" "$B/paper/index.pdf" "$B/paper-migrations" \
       "$B/paper/web/site_libs/quarto-html/quarto.js"; do
       want 200 "$url"
     done
     want 404 "$V/vercel.json"
     want 404 "$V/.env.local"
     for f in index.html app.js paper/index.html paper/web/index.html \
       paper/web/index.pdf paper-migrations/web/index.html; do
       if curl -s "$B/$f" | cmp - "$f"; then echo "same $f"; else fail "differs $f"; fi
     done
     for p in paper paper-migrations; do
       n=0
       for r in $(grep -oE '(src|href)="(figures|site_libs|index_files)/[^"]+"' \
         "$p/web/index.html" | cut -d'"' -f2 | sort -u); do
         want 200 "$B/$p/web/$r"
         n=$((n + 1))
       done
       test "$n" -gt 0 || fail "found no files in $p/web/index.html"
     done
     python3 ../../scripts/check_paper_links.py "$B" || fail "paper links"
     test "$failed" = 0 && echo "step 4 OK"
   )
   ```

   Then open `/paper` and `/paper-migrations` on policyengine.org and
   check that each manuscript is styled and that `/paper` shows the
   revision and date in `app/public/paper/index.html`.

5. **Remove the deploy worktree** from the main checkout:

   ```bash
   common=$(git rev-parse --git-common-dir) &&
     cd "$common/.." &&
     git worktree remove ../snap-qc-sim-deploy &&
     echo "step 5 OK"
   ```
