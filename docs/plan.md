# Class action claims helper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A private page of open class action settlements, refreshed weekly, with marks, watchlist and a copyable "fill this claim" request.

**Architecture:** `refresh.py` turns Claimday's CSV (+ the previous list) into one db document `lists/current`. A single-file artifact page reads it plus `marks/*` and `prefs/watchlist` from its db. A weekly scheduled cloud session fetches `refresh.py` from the artifact, runs it, writes the doc, emails the owner.

**Tech Stack:** Python 3 stdlib + pytest; plain HTML/CSS/JS page with artifact `db` capability; claude-artifacts tools; Gmail connector; scheduled task.

**Spec:** `docs/design.md`

## Global Constraints
- Never submit claims or tick attestations; fill request says so explicitly.
- No personal details in the page or db; profile lives at `~/claims/profile.md` on the owner's computer.
- Footer credit: "Data: Claimday (claimday.96ssg.com), CC BY 4.0" with links.
- Links rendered only if they start with `https://`; all data via textContent/escaped.
- Source CSV header must equal `name,category,payout,proof_required,claim_deadline,official_claim_site,claimday_page` or refresh aborts.

## Review Focus
- Blank `proof_required` (7 rows today) → shown as "Proof: check site", not crash.
- Deadline already past or blank → past rows dropped by refresh; blank kept, sorted last.
- Settlement renamed/relisted → id = sha1(official_claim_site|name)[:12]; marks keyed by id, so a changed id just shows unmarked.
- Empty/missing previous doc (first run) → every item first_seen = today, "new" count reported as initial load.
- db unavailable/slow on page → 10 s timeout message, page still renders nothing broken.

---

### Task 1: refresh.py

**Files:** Create `refresh.py`, Test `tests/test_refresh.py`

**Interfaces:**
- Produces: `build(csv_text: str, prev: dict|None, today: str) -> dict` returning `{"refreshed": today, "items": [...], "stats": {"total", "new", "closing14", "no_proof"}}`; item keys `id,name,category,payout,proof,deadline,site,page,first_seen`. CLI: `python3 refresh.py CSV PREV_JSON_OR_- TODAY OUT_JSON` prints a plain-text summary (counts + up to 10 new items + items closing within 14 days).

- [ ] Tests: header mismatch raises ValueError; past deadlines dropped; sorted by deadline, blanks last; first_seen carried from prev by id, else today; stats.new counts first_seen==today; closing14 counts deadline within 0..14 days; non-https URLs blanked.
- [ ] Run, see fail; implement; run, see pass against fixture and the real cloned CSV.

### Task 2: Page

**Files:** Create `site/index.html`

- [ ] Renders from `lists/current`, `marks/<id>` ({status:"filed"|"skip", at}), `prefs/watchlist` ({terms:[...]}) with onSnapshot.
- [ ] Header stats; watchlist band; filters (proof, category, search, show hidden); rows with badges, links, Copy fill request, Filed, Not for me, Undo.
- [ ] Profile template panel with Copy button. Fill request text includes official URL and the safety rules.
- [ ] Check in artifact emulator / Playwright with sample data: no console errors, 360px width OK.

### Task 3: Publish + seed

- [ ] publish_files `index.html` + `refresh.py` (as `refresh.py.txt` if .py refused); declare `{db:{}}`.
- [ ] Run refresh on today's CSV, db_write_files `lists/current`; verify page renders live data.

### Task 4: Weekly task + email

- [ ] create_trigger: Mondays, fresh session, push notification; prompt self-contained (clone mirror, read_file refresh script, db_get prev as_file, run, db_write_files with ifVersion, email summary + link to owner).
- [ ] Fire once to verify; send launch email with the link.
