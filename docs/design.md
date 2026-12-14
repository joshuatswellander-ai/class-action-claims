# Class action claims helper: design

2026-12-12. Short design (approved in conversation: "my own setup, sounds right, run with it", without Gmail/Monarch matching).

## Intent
Find open class action settlements without paying an app or handing over personal data, and make filing quick: Claude pre-fills each claim form, the owner reviews and clicks Submit. Nothing is ever filed automatically.

## Goals
- One private page listing every open US settlement, soonest deadline first, refreshed weekly.
- Quick filtering to what's worth a look: no proof needed, category, payout, search, a personal watchlist of companies.
- Mark settlements "filed" or "not for me" so the list shrinks to what's left; marks survive the weekly refresh.
- For any settlement, one click copies a request the owner pastes into Claude (with Claude in Chrome) on their computer, which fills the official form from their profile and stops before Submit.

## Non-goals
- No matching against Gmail, Monarch or any personal history (owner's call).
- No eligibility judgement: the page shows what the source says; the official site decides.

## Anti-goals (failure even if it works)
- Anything submitting a claim, ticking an attestation or a "I purchased..." box without the owner.
- Personal details (name, address, phone) stored in the cloud page or its data.
- Filing on any site other than the official administrator's.

## Constraints found
- Artifact pages cannot fetch other hosts, so data must be written into the page's db by Claude.
- Settlement sites (topclassactions, classaction.org, openclassactions, claimday.96ssg.com) are blocked from this cloud environment; github.com is reachable.
- Source: Claimday `open-settlements.csv`, mirrored daily at github.com/96ssg/class-action-settlements-data, CC BY 4.0 (credit "Claimday (claimday.96ssg.com)" with a link). Columns: name, category, payout, proof_required, claim_deadline, official_claim_site, claimday_page. No eligibility text, so the page links to Claimday's summary and the official site for "who qualifies".
- Form filling needs the owner's own browser: Claude in Chrome (or the Claude desktop app's browser) on their computer.

## Approaches considered
1. **Private artifact page + db, refreshed by a weekly scheduled Claude session (chosen).** Always available at one link, works on phone, marks kept server-side; refresh costs one short session a week.
2. Page with data baked into the HTML and marks in localStorage. Simpler, but marks are lost per device/browser and every refresh rewrites the page.
3. Local script on the owner's computer producing an HTML file. Keeps everything local but needs the owner to run it and gives no phone access.

## Design
- **Page** ("Open settlements"): list sorted by deadline; each row shows name, category, payout, proof badge, deadline with days left, "new this week" badge, links to official claim site and Claimday summary, buttons: Copy fill request, Filed, Not for me. Filters: proof (no proof / optional / required), category, search, show watchlist only, show hidden. Watchlist: companies/keywords the owner adds; matches highlighted and sorted into a "Watchlist matches" band at top. Header line: count open, count closing in 14 days, last refreshed date. Source credit in footer.
- **Data (db)**: `settlements/<id>` one doc per settlement (id = stable hash of official_claim_site + name), fields from CSV plus `first_seen`; `meta/refresh` with date and counts; `marks/<id>` {status: filed|skip, at}; `prefs/watchlist` {terms: [...]}. Rules: everyone signed in may read (it's private to owner anyway), writes owner only.
- **Weekly refresh**: scheduled task, Mondays, fresh cloud session: clone the mirror, parse CSV, upsert settlements (keeping first_seen), delete ones no longer listed, write meta. Push notification when done with count of new settlements and ones closing within 14 days. Also emails the owner (Gmail connector, to their own address, at their request) a short summary with the page link. The page link is also emailed once at launch.
- **Fill request** (copied text): tells Claude to open the official claim URL in Chrome, read the owner's profile file on their computer (`~/claims/profile.md`; the page shows a template to copy), fill only what the profile answers, leave any question about purchases, eligibility or attestation for the owner, never submit, then list what it left blank.

## Left to the builder
Visual design, exact id hash, the schedule's minute, wording of the fill request and profile template.
