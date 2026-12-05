# APK Lab

APK Lab lists Tanzir Rahman's small Android apps, the ones distributed outside Google Play. It lives at https://tanzir71.github.io/android-apk-lab/.

The site is generated. A Python script reads each app's latest GitHub Release, takes the facts from the APK itself, and writes a static site. Each app page shows:

- who signed the app (the signing-certificate SHA-256),
- what it can touch (every permission, in plain words),
- which install routes still work on the visitor's phone: direct APK, Obtainium, or USB from a computer.

Android's sideloading rules are modelled as data in `data/rules.yaml`, so each app's warnings and install steps are computed instead of written by hand. The rules covered are Google developer verification, Play Protect's SMS-app block, restricted settings, and Samsung Auto Blocker.

App source code is not in this repo. Each app has its own repo and releases.

## How it fits together

```text
apps/<slug>/app.yaml        Human words and choices: name, summary, features, permission notes,
                            where releases live, the pinned signer, Google registration status
data/releases/<slug>.json   Facts read from each release's APK by tools/ingest.py (never edited by hand)
data/rules.yaml             Platform rules: what triggers each one, which routes it affects, sources
data/permissions.yaml       A plain-language label for every Android permission an app uses
data/routes.yaml            The install routes and their wording
site.yaml                   Site settings, feature flags and page budgets
site/templates/             Jinja templates, one per page type plus partials
site/static/                CSS, JS, self-hosted Geist fonts, WebP screens and icons
tools/                      discover, ingest, build, check (see below)
_site/                      Build output (not committed)
```

The build writes:

- the home catalog,
- a page per app at `/<slug>/`, and an install stepper at `/<slug>/install/`,
- `/verify/`, `/rules/`, `/builders/` and `/usb/`,
- `apps.json`, `feed.json` (JSON Feed 1.1), `llms.txt`, and a `.md` twin for each page,
- `sitemap.xml`, `robots.txt`, `404.html`, and schema.org data on each app page.

All the old URLs (`/bengal-ledger/`, `/pocket-crm/` and so on) still resolve, and so do the old download links under `/<slug>/assets/`.

The site is plain HTML, CSS and a little vanilla JS. Every page works without JS. It makes no runtime calls to other hosts, and the fonts are self-hosted.

## Commands

Python 3.11 or newer. The discover and ingest steps need the GitHub CLI, logged in with `gh auth login`.

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python tools/discover.py --owner tanzir71 > data/inventory.json   # find Android repos and their latest releases
python tools/ingest.py --all                                       # download release APKs, write data/releases/*.json
python tools/build.py                                              # data -> _site/, no network
python -m http.server -d _site 8000                                # preview at http://localhost:8000/
python tools/check.py                                              # schemas, links, italics, contrast, page weight
python tools/check.py --external                                   # also HEAD-check external links (warnings only)

python -m pytest                                                   # Python tests (APK_LAB_SKIP_DOWNLOADS=1 to stay offline)
node --test tests/js/*.test.js                                     # verify.js tests, Node 20+, no dependencies
python tools/make_sig_fixtures.py                                  # re-cut the signing-block fixtures the JS tests use
```

Useful `ingest.py` flags:

| Flag | What it does |
|---|---|
| `--slug <slug>` | Ingest one app. Repeat the flag for more. |
| `--force` | Re-read versions that are already recorded. |
| `--no-screens` | Skip screenshot conversion. |
| `--summary FILE` | Write the Markdown change summary that the ingest PR uses. |

The ingest refuses to write an app's data when one of its gates fails. Each failure is a decision for the owner:

| What happened | What to do |
|---|---|
| The APK's signer isn't one of `signer.sha256` in `app.yaml` | Add the new value there, if the key change was intended. Keep the old one under `signer.previous`. |
| The APK is debug-signed and `signer.debug_ok` is false | Re-sign with a release key, or set `debug_ok: true` knowingly. |
| A permission has no entry in `data/permissions.yaml` | Write a label for it. |
| A runtime or special permission has no line in `permission_notes` | Say why the app needs it. |
| An app that never had INTERNET now asks for it | Re-run with `--allow-new-internet`, if that's intended. |
| The package changed, or the versionCode didn't go up | Fix the release. |
| The APK doesn't match a published checksum (`*.sha256`, `SHA256SUMS` or `latest.json`) | Fix the release. |

## Add an app

1. **Publish a GitHub Release** in the app's repo. Attach the APK, either one per ABI or a single universal build. Checksum files (`*.sha256`, `SHA256SUMS`) and a `latest.json` are optional. If they're present, the ingest checks the APK against them.
2. **Copy a folder.** Copy `apps/dayline/` to `apps/<slug>/` and edit `app.yaml`:
   - `name`, `job`, `status`, `summary`, `short`, `description` and `features`: the words on the page.
   - `release.repo`, `release.tag_prefix` and `release.asset_patterns`: where to find the APKs.
   - `signer.sha256`: the SHA-256 of the release certificate, from `apksigner verify --print-certs`. If the value is wrong, the ingest stops and prints the APK's actual fingerprint.
   - `permission_notes`: one sentence per sensitive permission, saying why the app needs it.
   - `screens`: screenshot paths in the app repo. The ingest converts them to WebP at 360 and 720 px.
3. **Ingest and check.** Run `python tools/ingest.py --slug <slug>`, then `build.py` and `check.py`. Commit `apps/<slug>/`, `data/releases/<slug>.json` and the new screens.

Don't commit APKs here. They live in GitHub Releases.

## Workflows

- **`.github/workflows/pages.yml`** runs on every push and pull request: the Python and Node tests, the build, and `check.py --external`. On `main` it also deploys `_site/` to GitHub Pages.
- **`.github/workflows/ingest.yml`** runs daily at 03:17 UTC, and can be started by hand. It discovers repos, ingests, builds and checks. When release data, permissions, screens or icons change, it pushes branch `ingest/auto` and opens or updates one pull request, with a readable summary: new versions, new permissions and signer changes. If a gate fails, the run fails, and nothing is merged automatically.

## Deploy by hand

Use this when Actions can't run, for example when the Actions quota is used up. Set Pages to serve the `gh-pages` branch, then run:

```bash
python tools/deploy_pages.py           # build, check, commit _site/ to gh-pages; prints the push command
python tools/deploy_pages.py --push    # same, and push
```

The branch holds only the built site, plus `.nojekyll`. Each deploy adds one commit named after the source commit, so `git log gh-pages` is the deploy history.

## Owner setup

These are repo settings, so the workflows can't do them:

- Settings › Pages › Build and deployment › Source:
  - **GitHub Actions**, if `pages.yml` deploys from `main`;
  - or **Deploy from a branch**, branch `gh-pages`, folder `/ (root)`, for deploys by hand.
- Settings › Actions › General › Workflow permissions: tick **Allow GitHub Actions to create and approve pull requests**. Without it, the daily ingest pushes `ingest/auto` but can't open the PR. The run then fails and links to a page where you can open the PR by hand.
- Add the `APK_LAB_READ_TOKEN` secret: a fine-grained token with read access to the private app repos' contents. Without it, the daily ingest sees public repos only, and leaves `data/inventory.json` alone.
- Settings › General: tick **Template repository**, so the "Use this template" link on `/builders/` works.

## Legacy files

The hand-written pages from the first version are still in the tree: `index.html`, `styles.css`, `site.js`, and `<slug>/index.html` with `assets/*.apk`. The build doesn't use them, except the committed 1.0.0 APKs. Those still serve the apps that have no public release yet (`legacy_apk` in `app.yaml`). They will be removed once every app has a public release.
