# Strand Discovery

Discovery catalogs (streaming services, studios, franchises, networks, awards lists, themes, directors, actors, stand-up) generated daily from
TMDB and served as a static Stremio catalog addon via GitHub Pages, plus uniform card artwork for the Strand media app.

- `generator/` — catalog builder (`spec.json` describes every card), arrival logger, watcher, accuracy audit, art renderer.
- `art/` — generated card artwork (`art/cards/`), fonts, and licenses.
- `pc-timer/` — Windows scheduled task (`StrandWatch`) that triggers `watch.yml` every 5 minutes.
- `.github/workflows/` — daily build/deploy, 5-min watcher, weekly keepalive, weekly accuracy, yearly refresh, PR tests.

Personal, non-commercial use only.

<img src="art/tmdb-logo.svg" alt="TMDB" width="160">

This product uses the TMDB API but is not endorsed or certified by TMDB.

Streaming availability is watch-provider data from [JustWatch](https://www.justwatch.com), provided through TMDB.
Subscription services count titles included in the subscription; Tubi and Pluto TV count free/ad-supported titles;
Plex also includes rentals.

## Workflows (UTC)

| Workflow | Schedule | Purpose |
|---|---|---|
| `build-and-deploy` | Daily 07:17 | Runs `first_seen.py`, `arrivals.py`, `build.py` (with count/drop guards), deploys to GitHub Pages, and updates the `health` issue via `health.py`. Supports partial rebuilds (`cards=<slugs>`) and dry runs (`deploy=false`). |
| `watch` | Every 5 min (via `pc-timer/`) | Runs `watch.py` when repo var `SD_WATCH=on`. Polls 5 news feeds, 3 MDBList exports, and 42 TMDB discover fingerprints; dispatches a partial `build.yml` for changed shelves (or full build if >150 shelves). |
| `weekly-status` | Mon 08:43 | Commits counts-only `status/last-build.txt` via `KEEPALIVE_DEPLOY_KEY` so GitHub keeps scheduled workflows active. |
| `weekly-accuracy` | Mon 09:37 | Read-only precision/recall audit (`accuracy_check.py`) against TMDB/JustWatch, Wikidata, and `official_arrivals.csv`; keeps one `accuracy` issue in sync. |
| `yearly-refresh` | Oct 1 09:23 | Re-reads Wikipedia award lists (`awards_wiki.py` + `awards_crosscheck.py`), pushes `awards-refresh-<year>` if changed, and opens review issues for awards and people (`people_review.py`). |
| `tests` | PR / manual | Offline unittest suite + `no_flood_test.py` + `circuit_breaker_test.py`. |

## PC Timer (`pc-timer/`)

GitHub's `*/5` cron ran only every 4–5 hours, so `watch.yml` is dispatched by Windows scheduled task **StrandWatch**
running `pc-timer/watch-dispatch.ps1` every 5 minutes (logs to `%LOCALAPPDATA%\strand-watch\watch.log`, rolls at 400 KB).

- Install: `powershell -NoProfile -ExecutionPolicy Bypass -File pc-timer\install-task.ps1` (`-WhatIf` to preview)
- Uninstall: `powershell -NoProfile -ExecutionPolicy Bypass -File pc-timer\install-task.ps1 -Uninstall`

## Alerts & Rollback

- **Which commit is live:** `git_sha` and `built_at_utc` in the published `summary.json`.
- **Failed builds never replace the live site.** GitHub Pages keeps serving the last good deploy.
- **Rollback:** revert the bad commit on `main` and re-run `build-and-deploy` (or re-run the `deploy` job of the last good run within 1 day).
- **Health issue (`health` label):** opened/commented only on build or deploy failure, or when a deployed catalog lost more than 70% of its items; closed automatically only by a later run that deploys successfully (a dry run, skipped or failed deploy leaves it open, as does a successful partial rebuild).
- **Secrets & variables:** `TMDB_API_KEY`, `SD_STATE_KEY` (AES-256 backup of `first_seen` state), `KEEPALIVE_DEPLOY_KEY`; vars `SD_SCHEDULE_DEPLOY=on`, `SD_WATCH=on`, optional `SD_ARRIVALS_SINGLE_SOURCE_DROP=1`.

## Local Tests

```bash
python -m unittest discover -v tests
python tests/no_flood_test.py . /tmp/no-flood
python tests/circuit_breaker_test.py . /tmp/breaker
```
