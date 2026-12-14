"""Build and optionally send an Open Settlements email digest via the `gmail` CLI.

Usage:
    python3 send_digest.py --to you@example.com --url https://... [--send | --draft]
"""
from __future__ import annotations

import argparse
import datetime
import json
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def load_settlements() -> dict:
    for p in (ROOT_DIR / "my-data" / "settlements.json", ROOT_DIR / "data" / "settlements.json"):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError("settlements.json not found")


def load_marks() -> dict[str, dict]:
    p = ROOT_DIR / "my-data" / "marks.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def build_markdown(doc: dict, marks: dict, tracker_url: str) -> tuple[str, str]:
    refreshed = doc.get("refreshed") or datetime.date.today().isoformat()
    items = doc.get("items") or []
    end = (datetime.date.fromisoformat(refreshed) + datetime.timedelta(days=14)).isoformat()

    unmarked = [i for i in items if i["id"] not in marks]
    has_old = any(i.get("first_seen") != refreshed for i in items)
    new_items = [i for i in unmarked if has_old and i.get("first_seen") == refreshed]
    soon_unmarked = [i for i in unmarked if i.get("deadline") and i["deadline"] <= end]
    soon_all = [i for i in items if i.get("deadline") and i["deadline"] <= end]
    filed = [i for i in items if marks.get(i["id"], {}).get("status") == "filed"]

    subject = f"Open Settlements Digest ({refreshed}) — {len(unmarked)} to review"
    lines = [
        f"# Open Class Action Settlements ({refreshed})",
        "",
        f"**Tracker link:** [{tracker_url}]({tracker_url})",
        "",
        f"- **Total open settlements:** {len(items)}",
        f"- **Left to review (unmarked):** {len(unmarked)} ({len(new_items)} new this week)",
        f"- **Closing within 14 days:** {len(soon_unmarked)} unmarked ({len(soon_all)} overall)",
        f"- **Filed so far:** {len(filed)} | **Skipped:** {sum(1 for m in marks.values() if m.get('status') == 'skip')}",
    ]

    if new_items:
        lines += ["", "## New this week (unmarked)"]
        for i in new_items[:15]:
            proof = i.get("proof") or "Proof: check site"
            dl = i.get("deadline") or "no deadline listed"
            link = f" — [Claim site]({i['site']})" if i.get("site") else ""
            lines.append(f"- **{i['name']}** ({i.get('payout', '')}; {proof}; deadline {dl}){link}")
        if len(new_items) > 15:
            lines.append(f"- ...and {len(new_items) - 15} more")

    if soon_unmarked:
        lines += ["", "## Closing within 14 days (unmarked)"]
        for i in soon_unmarked[:15]:
            proof = i.get("proof") or "Proof: check site"
            lines.append(f"- **{i['deadline']}**: {i['name']} ({proof})")
        if len(soon_unmarked) > 15:
            lines.append(f"- ...and {len(soon_unmarked) - 15} more")
    elif not unmarked:
        lines += [
            "",
            "You're all caught up — every currently listed settlement is already marked filed or skipped.",
        ]

    if filed:
        lines += ["", "## Your filed claims"]
        for i in filed:
            lines.append(f"- {i['name']} (deadline {i.get('deadline') or 'n/a'})")

    lines += [
        "",
        "---",
        "Data: [Claimday (claimday.96ssg.com)](https://claimday.96ssg.com/claims/), CC BY 4.0. "
        "Not legal advice — always confirm eligibility and file only on the official administrator's site.",
    ]
    return subject, "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or send the Open Settlements Gmail digest.")
    parser.add_argument("--to", required=True, help="Recipient email address")
    parser.add_argument("--url", required=True, help="Tracker URL to include in the email")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--send", action="store_true", help="Send the email via gmail CLI")
    mode.add_argument("--draft", action="store_true", help="Create a Gmail draft instead of sending")
    args = parser.parse_args()

    subject, body = build_markdown(load_settlements(), load_marks(), args.url)
    if args.send:
        subprocess.run(
            ["gmail", "mutate", "send", "--to", args.to, "--subject", subject, "--md", "--body", body],
            check=True,
        )
    elif args.draft:
        subprocess.run(
            ["gmail", "mutate", "create-draft", "--to", args.to, "--subject", subject, "--md", "--body", body],
            check=True,
        )
    else:
        print(f"Subject: {subject}\n\n{body}")


if __name__ == "__main__":
    main()
