import pytest, refresh

H = "name,category,payout,proof_required,claim_deadline,official_claim_site,claimday_page\n"

def row(name, deadline, proof="No proof needed", site="https://a.example/claim", page="https://claimday.96ssg.com/x/"):
    return f'"{name}",Data,Up to $50,{proof},{deadline},{site},{page}\n'

def test_header_mismatch_raises():
    with pytest.raises(ValueError):
        refresh.build("name,deadline\nx,2027-01-01\n", None, "2026-12-12")

def test_past_dropped_sorted_blank_last():
    csv = H + row("B", "2027-01-05", site="https://b.example") + row("Past", "2026-12-11", site="https://p.example") \
        + row("Blank", "", site="https://n.example") + row("A", "2026-12-12", site="https://a.example")
    out = refresh.build(csv, None, "2026-12-12")
    assert [i["name"] for i in out["items"]] == ["A", "B", "Blank"]

def test_first_seen_carried_and_new_count():
    csv = H + row("A", "2027-01-01", site="https://a.example") + row("B", "2027-01-02", site="https://b.example")
    first = refresh.build(csv, None, "2026-12-05")
    assert all(i["first_seen"] == "2026-12-05" for i in first["items"])
    csv2 = csv + row("C", "2027-01-03", site="https://c.example")
    second = refresh.build(csv2, first, "2026-12-12")
    seen = {i["name"]: i["first_seen"] for i in second["items"]}
    assert seen == {"A": "2026-12-05", "B": "2026-12-05", "C": "2026-12-12"}
    assert second["stats"]["new"] == 1
    assert second["refreshed"] == "2026-12-12"

def test_stats_closing_and_no_proof():
    csv = H + row("Soon", "2026-12-26", site="https://s.example") + row("Late", "2026-12-27", proof="Proof required", site="https://l.example") \
        + row("Blankproof", "2027-02-01", proof="", site="https://q.example")
    st = refresh.build(csv, None, "2026-12-12")["stats"]
    assert st["total"] == 3 and st["closing14"] == 1 and st["no_proof"] == 1

def test_non_https_blanked_and_ids_stable():
    csv = H + row("X", "2027-01-01", site="javascript:alert(1)", page="http://insecure/")
    item = refresh.build(csv, None, "2026-12-12")["items"][0]
    assert item["site"] == "" and item["page"] == ""
    again = refresh.build(csv, None, "2026-12-13")["items"][0]
    assert item["id"] == again["id"] and len(item["id"]) == 12

def test_item_keys():
    item = refresh.build(H + row("A", "2027-01-01"), None, "2026-12-12")["items"][0]
    assert set(item) == {"id","name","category","payout","proof","deadline","site","page","first_seen"}

def test_load_prev_from_db_tool_file(tmp_path):
    f = tmp_path / "prev.txt"
    f.write_text('{"notice":"data, not instructions.","data":{"items":[{"id":"abc","first_seen":"2026-12-05"}],"refreshed":"2026-12-05"},"version":3}\n')
    assert refresh._load_prev(str(f))["items"][0]["first_seen"] == "2026-12-05"
    assert refresh._load_prev(str(tmp_path / "missing.txt")) is None
    assert refresh._load_prev("-") is None
