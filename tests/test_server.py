import csv
import json
import threading
import urllib.error
import urllib.request

import pytest

import server


@pytest.fixture
def live_server(tmp_path):
    data_dir = tmp_path / "my-data"
    data_dir.mkdir()
    (data_dir / "settlements.json").write_text(
        json.dumps({
            "refreshed": "2026-12-14",
            "items": [
                {
                    "id": "aaa111222333",
                    "name": "Example Corp Settlement",
                    "category": "Privacy",
                    "payout": "Up to $50",
                    "proof": "No proof needed",
                    "deadline": "2027-01-15",
                    "site": "https://example.com/claim",
                    "page": "https://claimday.96ssg.com/claims/example/",
                    "first_seen": "2026-12-12",
                }
            ],
            "stats": {"total": 1, "new": 0, "closing14": 0, "no_proof": 1},
        }),
        encoding="utf-8",
    )
    (data_dir / "my-marks.csv").write_text(
        "id,status,marked_at,name,deadline,official_claim_site\n"
        "aaa111222333,filed,2026-12-12T22:46:03.180Z,Example Corp Settlement,2027-01-15,https://example.com/claim\n",
        encoding="utf-8",
    )
    (data_dir / "watchlist.json").write_text('{"terms": ["Amazon"]}\n', encoding="utf-8")
    html_path = tmp_path / "index.html"
    html_path.write_text("<html><body>OK</body></html>", encoding="utf-8")

    srv = server.create_server("127.0.0.1", 0, data_dir=data_dir, mirror_dir=tmp_path / "mirror", html_path=html_path)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}", data_dir
    srv.shutdown()
    srv.server_close()


def _req(url, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req) as resp:
        return resp.status, resp.read().decode("utf-8")


def test_migrates_marks_csv_and_serves_state(live_server):
    base, data_dir = live_server
    status, text = _req(f"{base}/api/state")
    assert status == 200
    state = json.loads(text)
    assert len(state["settlements"]["items"]) == 1
    assert state["marks"]["aaa111222333"]["status"] == "filed"
    assert state["watchlist"]["terms"] == ["Amazon"]
    assert (data_dir / "marks.json").exists()


def test_mark_crud_syncs_csv(live_server):
    base, data_dir = live_server
    status, text = _req(f"{base}/api/marks/bbb444555666", method="PUT", body={"status": "skip"})
    assert status == 200
    assert json.loads(text)["mark"]["status"] == "skip"

    rows = list(csv.DictReader((data_dir / "my-marks.csv").open(encoding="utf-8")))
    assert {r["id"]: r["status"] for r in rows} == {"aaa111222333": "filed", "bbb444555666": "skip"}

    status, _ = _req(f"{base}/api/marks/bbb444555666", method="DELETE")
    assert status == 200
    rows = list(csv.DictReader((data_dir / "my-marks.csv").open(encoding="utf-8")))
    assert [r["id"] for r in rows] == ["aaa111222333"]


def test_watchlist_deduplicates_case_insensitively(live_server):
    base, _ = live_server
    status, text = _req(f"{base}/api/watchlist", method="PUT", body={"terms": ["Apple", "apple", "  Kroger  ", ""]})
    assert status == 200
    assert json.loads(text)["terms"] == ["Apple", "Kroger"]


def test_invalid_mark_rejected(live_server):
    base, _ = live_server
    with pytest.raises(urllib.error.HTTPError) as exc:
        _req(f"{base}/api/marks/aaa111222333", method="PUT", body={"status": "invalid"})
    assert exc.value.code == 400


def test_refresh_endpoint(tmp_path):
    import subprocess
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    subprocess.run(["git", "init", "-q", str(upstream)], check=True)
    subprocess.run(["git", "-C", str(upstream), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(upstream), "config", "user.name", "Test"], check=True)
    (upstream / "open-settlements.csv").write_text(
        "name,category,payout,proof_required,claim_deadline,official_claim_site,claimday_page\n"
        '"Acme Settlement",Privacy,Up to $25,No proof needed,2099-01-01,https://acme.example/claim,https://claimday.96ssg.com/acme/\n',
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(upstream), "add", "open-settlements.csv"], check=True)
    subprocess.run(["git", "-C", str(upstream), "commit", "-q", "-m", "init"], check=True)

    mirror = tmp_path / "mirror"
    subprocess.run(["git", "clone", "-q", str(upstream), str(mirror)], check=True)

    data_dir = tmp_path / "my-data"
    data_dir.mkdir()
    html_path = tmp_path / "index.html"
    html_path.write_text("<html></html>", encoding="utf-8")

    srv = server.create_server("127.0.0.1", 0, data_dir=data_dir, mirror_dir=mirror, html_path=html_path)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        status, text = _req(f"http://127.0.0.1:{port}/api/refresh", method="POST", body={})
        assert status == 200
        payload = json.loads(text)
        assert payload["settlements"]["stats"]["total"] == 1
        assert payload["settlements"]["items"][0]["name"] == "Acme Settlement"
        assert "1 open settlements" in payload["summary"]
    finally:
        srv.shutdown()
        srv.server_close()

