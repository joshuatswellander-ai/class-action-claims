"""Turn Claimday's open-settlements CSV into the page's `lists/current` document.

Usage: python3 refresh.py CSV PREV_JSON_OR_- TODAY(YYYY-MM-DD) OUT_JSON
PREV_JSON may be a db_get/db_list file; the first JSON object holding "items" is used.
"""
import csv, datetime, hashlib, io, json, sys

HEADER = ["name", "category", "payout", "proof_required", "claim_deadline", "official_claim_site", "claimday_page"]


def _https(url):
    url = (url or "").strip()
    return url if url.startswith("https://") else ""


def _id(site, name):
    return hashlib.sha1(f"{site}|{name}".encode()).hexdigest()[:12]


def build(csv_text, prev, today):
    reader = csv.reader(io.StringIO(csv_text.lstrip("﻿")))
    if [h.strip() for h in next(reader, [])] != HEADER:
        raise ValueError("unexpected CSV header")
    seen = {i["id"]: i.get("first_seen") or today for i in (prev or {}).get("items", [])}
    items = {}
    for r in reader:
        if len(r) != len(HEADER) or not r[0].strip():
            continue
        name, cat, payout, proof, deadline, site, page = (c.strip() for c in r)
        if deadline and deadline < today:
            continue
        site, page = _https(site), _https(page)
        iid = _id(site, name)
        items[iid] = dict(id=iid, name=name, category=cat, payout=payout, proof=proof,
                          deadline=deadline, site=site, page=page, first_seen=seen.get(iid, today))
    rows = sorted(items.values(), key=lambda i: (i["deadline"] == "", i["deadline"], i["name"]))
    end = (datetime.date.fromisoformat(today) + datetime.timedelta(days=14)).isoformat()
    stats = dict(total=len(rows),
                 new=sum(i["first_seen"] == today for i in rows),
                 closing14=sum(bool(i["deadline"]) and i["deadline"] <= end for i in rows),
                 no_proof=sum(i["proof"] == "No proof needed" for i in rows))
    return dict(refreshed=today, items=rows, stats=stats)


def _load_prev(path):
    if path == "-":
        return None
    try:
        text = open(path, encoding="utf-8").read()
    except FileNotFoundError:
        return None
    dec = json.JSONDecoder()
    i = text.find("{")
    while i != -1:  # db tool files may wrap the document; find the object with "items"
        try:
            obj, _ = dec.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        stack = [obj]
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                if isinstance(o.get("items"), list):
                    return o
                stack.extend(o.values())
            elif isinstance(o, list):
                stack.extend(o)
        i = text.find("{", i + 1)
    return None


def summary(doc):
    s = doc["stats"]
    end = (datetime.date.fromisoformat(doc["refreshed"]) + datetime.timedelta(days=14)).isoformat()
    new = [i for i in doc["items"] if i["first_seen"] == doc["refreshed"]]
    soon = [i for i in doc["items"] if i["deadline"] and i["deadline"] <= end]
    lines = [f"{s['total']} open settlements, {s['new']} new this week, {s['closing14']} closing within 14 days, "
             f"{s['no_proof']} need no proof."]
    if 0 < len(new) < s["total"]:
        lines += ["", "New this week:"] + [f"- {i['name']} ({i['payout']}; {i['proof'] or 'proof: check site'}; deadline {i['deadline'] or 'n/a'})" for i in new[:10]]
        if len(new) > 10:
            lines.append(f"- ...and {len(new) - 10} more")
    if soon:
        lines += ["", "Closing within 14 days:"] + [f"- {i['deadline']}: {i['name']} ({i['proof'] or 'proof: check site'})" for i in soon[:15]]
        if len(soon) > 15:
            lines.append(f"- ...and {len(soon) - 15} more")
    return "\n".join(lines)


if __name__ == "__main__":
    src, prev_path, today, out = sys.argv[1:5]
    doc = build(open(src, encoding="utf-8").read(), _load_prev(prev_path), today)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    print(summary(doc))
