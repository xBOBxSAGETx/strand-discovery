# Strand Discovery

**LIVE.** The GitHub Pages catalog feed built here is what Strand on Apple TV reads now. Prod deploys are a tripwire.

- **Deploy:** `build-and-deploy` (GitHub Actions) builds and deploys `main` nightly. A merge to `main` goes live on the next run.
- **Removing cards on purpose:** the nightly run fails its guard. After the merge, run `build-and-deploy` by hand with `allow_catalog_removal=true`.
- **Rollback:** tag `main` as `pre-<change>` before a risky change. To roll back, revert on `main` and re-run `build-and-deploy` (details: README, "Alerts & Rollback").
- **Branches:** never push straight to `main`; open a PR and let `tests` pass.
- **Tests:** `pip install -r requirements-dev.txt`, then `python -m unittest discover tests`.
