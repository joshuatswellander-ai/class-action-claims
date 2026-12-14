# Class Action Settlements Tracker (Antigravity)

Migrated from the Claude artifact export to run directly in Antigravity with a local file-backed Python 3 stdlib server (`server.py`) and zero external runtime dependencies.

## What's here
- `server.py`: Local HTTP server (`http://127.0.0.1:8765`) serving `index.html` and persisting marks, watchlist, and refreshed settlements in `my-data/`. Automatically migrates `my-data/my-marks.csv` to `my-data/marks.json` and keeps `my-data/my-marks.csv` synced on every change.
- `index.html`: The Open Settlements web UI (filtering, watchlist, one-click refresh from Claimday's GitHub mirror, CSV export, and copyable Antigravity fill requests).
- `refresh.py`: Plain Python 3 script that turns Claimday's CSV into `my-data/settlements.json` while preserving `first_seen` dates.
- `my-data/`:
  - `settlements.json`: Open settlements as of the latest refresh.
  - `marks.json` & `my-marks.csv`: Your filed and skipped marks (kept in sync automatically).
  - `watchlist.json`: Your saved watchlist terms.
- `data-mirror/`: Shallow clone of `https://github.com/96ssg/class-action-settlements-data.git`.
- `profile-template.md`: Save as `~/claims/profile.md` on your own computer (never store personal details in this repo or `my-data/`).
- `fill-request-template.txt`: Copyable prompt for an Antigravity desktop/IDE browser session.
- `tests/`: Pytest suite (`test_refresh.py` and `test_server.py`).
- `page.html`: Original Claude artifact export kept for reference.
- `docs/`: Original design notes and build plan.

## Running
```bash
python3 server.py --port 8765
```

## Refreshing settlements
Click **Refresh list** in the web UI, or run:
```bash
git -C data-mirror pull --ff-only
python3 refresh.py data-mirror/open-settlements.csv my-data/settlements.json $(date -u +%F) my-data/settlements.json
```

## Running tests
```bash
python3 -m pytest -v
```

## Data credit
Data: [Claimday (claimday.96ssg.com)](https://claimday.96ssg.com/claims/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Not legal advice. Always confirm eligibility and deadlines on the official administrator's site, and file only there.
