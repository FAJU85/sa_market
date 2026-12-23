# Ops Checklist — sa_market

Trading-signals Telegram bot: Python 3.11, aiogram + FastAPI webhook
(`bot_main.py`, `config/`, `core/`, `modules/`, `services/`, `utils/`),
aiosqlite storage, Docker (`Dockerfile`, `docker-compose.yml`),
dependencies in `requirements.txt`. Default branch: `main`.
There is currently no README and no test suite in the repo, and no other
GitHub Actions workflow — `.github/workflows/daily-ops.yml` is the only one.

## Daily — automated (09:00 Asia/Riyadh / 06:00 UTC, or manual dispatch)

`.github/workflows/daily-ops.yml` runs on schedule + `workflow_dispatch`
only (no push/PR triggers). No secrets are required or printed.

- [ ] **hygiene** — actionlint (`rhysd/actionlint:1.7.7`) on workflow files;
      tracked sensitive-file scan (`.env*` except `.env.example`, `*.pem`,
      `*.key`, `id_rsa*`, `secrets.toml`) and high-confidence secret-pattern
      scan (filenames only, never contents); tracked `__pycache__/` or local
      database files under `data/` fail the job.
- [ ] **dependency-audit** — `pip-audit -r requirements.txt` (Python 3.11).
      Note requirements use `>=` floors, so the audit resolves latest
      allowed versions; a new advisory can turn this red without a code change.
- [ ] **verify** — `python -m compileall -q bot_main.py config core modules
      services utils`, then `docker build -t sa-market:daily-ops .`
      (build only, nothing pushed). Optional live health check runs only if
      the repo variable `DAILY_OPS_HEALTH_URL` is set (e.g. the deployed
      `/webhook/health` URL) — set it under Settings → Secrets and variables
      → Actions → Variables; do not put tokens in it.
- [ ] **report** — all green: logs `GREEN` only. Any failure: creates or
      updates one open issue titled "Daily ops failure" (label `daily-ops`)
      with per-job results and the run link.

## Daily — manual (only when the failure issue appears)

- [ ] Open the linked run; fix the first failing job, in order
      hygiene → dependency-audit → verify.
- [ ] Hygiene hit: remove the file from git history if it ever held a real
      secret, rotate that secret, and confirm `.gitignore` covers it.
      Never paste secret values into issues, logs, or commits.
- [ ] Audit hit: bump the flagged package floor in `requirements.txt`,
      rebuild the image locally, re-run via `workflow_dispatch`.
- [ ] Verify hit: reproduce with the exact commands above; for Docker
      failures check the `python:3.11-slim` base and `requirements.txt`.
- [ ] Close the failure issue only after a green run.

## Weekly — manual

- [ ] Check the bot is actually alive where it is deployed (Telegram
      `/health` admin command / webhook health endpoint) and review recent
      container logs for repeated AI-service or webhook errors.
- [ ] Review `requirements.txt` for stale `>=` floors; consider pinning
      exact versions so builds and audits are reproducible.
- [ ] Confirm backups of the SQLite database (`data/`) exist outside the
      container and a restore has been tested at least once.
- [ ] Add a README (setup, required environment variables by name only,
      run/deploy commands) and a first test suite — pytest, pytest-asyncio
      and pytest-cov are already in `requirements.txt`, along with
      black/isort/flake8/mypy, but none are wired up yet. Once tests exist,
      add `python -m pytest -q` to the verify job.
- [ ] Prune large tracked binaries (e.g. video files) if they are not
      needed in git history.
