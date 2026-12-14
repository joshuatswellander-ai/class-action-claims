# Class Action Settlements Tracker (Antigravity)

Live tracker (auto-refreshed every Monday via GitHub Actions):
**https://joshuatswellander-ai.github.io/class-action-claims/**

Migrated from the Claude artifact export to run both:
1. **Hosted on GitHub Pages** (phone-accessible HTTPS link, refreshed every Monday at 14:00 UTC via `.github/workflows/weekly-refresh.yml`, with `localStorage` marks + CSV import/export).
2. **Locally via `server.py`** (Python 3 stdlib server storing marks in `my-data/marks.json` and keeping `my-data/my-marks.csv` synced on every edit).

## Privacy & safety boundaries
- Personal marks (`my-data/`), watchlist, and your profile (`~/claims/profile.md`) are **never committed** to this repository (`.gitignore` excludes `my-data/` and `profile.md`).
- Fill requests instruct Antigravity (in a local desktop/IDE session) to fill only basic contact/payment fields from `~/claims/profile.md`, leave all purchase/eligibility questions and attestations to you, and **never click Submit**.

## What's here
- `index.html`: Dual-mode Open Settlements web UI (automatically uses `server.py` locally or `./data/settlements.json` + `localStorage` on GitHub Pages, with Import/Export marks CSV).
- `server.py`: Local HTTP server (`http://127.0.0.1:8765`) with file-backed persistence and live refresh.
- `refresh.py`: Plain Python 3 script turning Claimday's CSV into `data/settlements.json` while preserving `first_seen` dates.
- `.github/workflows/weekly-refresh.yml`: Scheduled Monday refresh + GitHub Pages deploy + optional weekly SMTP email digest.
- `send_digest.py`: Formats and sends/drafts a settlement digest via Antigravity's `gmail` CLI.
- `profile-template.md` & `fill-request-template.txt`: Local profile template (`~/claims/profile.md`) and fill-request prompt.
- `tests/`: Pytest suite (`test_refresh.py` and `test_server.py`).

## Optional: automated Monday email from GitHub Actions
To have GitHub Actions also email you automatically every Monday after refreshing, add these repository secrets under **Settings → Secrets and variables → Actions**:
- `GMAIL_USER`: your Gmail address
- `GMAIL_APP_PASSWORD`: a [Google App Password](https://myaccount.google.com/apppasswords)
- `DIGEST_TO` *(optional)*: recipient address (defaults to `GMAIL_USER`)

## Running locally
```bash
python3 server.py --port 8765
```

## Running tests
```bash
python3 -m pytest -v
```

## Data credit
Data: [Claimday (claimday.96ssg.com)](https://claimday.96ssg.com/claims/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Not legal advice. Always confirm eligibility and deadlines on the official administrator's site, and file only there.
