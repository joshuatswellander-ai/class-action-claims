"""Local web server for the Open Settlements tracker (Antigravity edition).

Uses only the Python 3 standard library. Stores marks, watchlist, and refreshed
settlements in `my-data/` and keeps `my-data/my-marks.csv` synced on every edit.

Usage:
    python3 server.py [--host 127.0.0.1] [--port 8765]
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import re
import subprocess
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import refresh

ROOT_DIR = Path(__file__).resolve().parent
DATA_MIRROR_URL = "https://github.com/96ssg/class-action-settlements-data.git"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_BODY_BYTES = 1_000_000


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _atomic_write_json(path: Path, payload: object, *, pretty: bool = True) -> None:
    if pretty:
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    else:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    _atomic_write_text(path, text)


class ClaimsStore:
    """Thread-safe file-backed store for settlements, marks, and watchlist."""

    def __init__(self, data_dir: Path, mirror_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.mirror_dir = Path(mirror_dir)
        self.settlements_path = self.data_dir / "settlements.json"
        self.marks_json_path = self.data_dir / "marks.json"
        self.marks_csv_path = self.data_dir / "my-marks.csv"
        self.watchlist_path = self.data_dir / "watchlist.json"
        self._lock = threading.Lock()
        self._ensure_marks_migrated()

    def _ensure_marks_migrated(self) -> None:
        with self._lock:
            if self.marks_json_path.exists():
                return
            marks: dict[str, dict[str, str]] = {}
            if self.marks_csv_path.exists():
                with self.marks_csv_path.open("r", encoding="utf-8", newline="") as f:
                    for row in csv.DictReader(f):
                        iid = (row.get("id") or "").strip()
                        status = (row.get("status") or "").strip()
                        at = (row.get("marked_at") or "").strip()
                        if iid and status in ("filed", "skip"):
                            marks[iid] = {"status": status, "at": at}
            _atomic_write_json(self.marks_json_path, marks)

    def _read_settlements_unlocked(self) -> dict:
        if not self.settlements_path.exists():
            return {"refreshed": "", "items": [], "stats": {"total": 0, "new": 0, "closing14": 0, "no_proof": 0}}
        return json.loads(self.settlements_path.read_text(encoding="utf-8"))

    def _read_marks_unlocked(self) -> dict[str, dict[str, str]]:
        if not self.marks_json_path.exists():
            return {}
        raw = json.loads(self.marks_json_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        return {
            k: v
            for k, v in raw.items()
            if isinstance(v, dict) and v.get("status") in ("filed", "skip")
        }

    def _read_watchlist_unlocked(self) -> list[str]:
        if not self.watchlist_path.exists():
            return []
        raw = json.loads(self.watchlist_path.read_text(encoding="utf-8"))
        terms = raw.get("terms", []) if isinstance(raw, dict) else []
        return [t for t in terms if isinstance(t, str) and t.strip()]

    def _sync_marks_csv_unlocked(self, marks: dict[str, dict[str, str]]) -> None:
        settlements = self._read_settlements_unlocked()
        by_id = {i["id"]: i for i in settlements.get("items", []) if isinstance(i, dict) and "id" in i}

        existing_meta: dict[str, dict[str, str]] = {}
        if self.marks_csv_path.exists():
            with self.marks_csv_path.open("r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    iid = (row.get("id") or "").strip()
                    if iid:
                        existing_meta[iid] = row

        ordered = sorted(
            marks.items(),
            key=lambda kv: (0 if kv[1].get("status") == "filed" else 1, kv[1].get("at") or "", kv[0]),
        )
        tmp = self.marks_csv_path.with_suffix(".csv.tmp")
        self.marks_csv_path.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "status", "marked_at", "name", "deadline", "official_claim_site"])
            for iid, mark in ordered:
                item = by_id.get(iid) or {}
                prev = existing_meta.get(iid) or {}
                writer.writerow([
                    iid,
                    mark.get("status", ""),
                    mark.get("at", ""),
                    item.get("name") or prev.get("name", ""),
                    item.get("deadline") if iid in by_id else prev.get("deadline", ""),
                    item.get("site") or prev.get("official_claim_site", ""),
                ])
        os.replace(tmp, self.marks_csv_path)

    def get_state(self) -> dict:
        with self._lock:
            return {
                "settlements": self._read_settlements_unlocked(),
                "marks": self._read_marks_unlocked(),
                "watchlist": {"terms": self._read_watchlist_unlocked()},
            }

    def set_mark(self, iid: str, status: str) -> dict[str, str]:
        if not ID_RE.match(iid):
            raise ValueError("invalid settlement id")
        if status not in ("filed", "skip"):
            raise ValueError("status must be 'filed' or 'skip'")
        with self._lock:
            marks = self._read_marks_unlocked()
            now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            mark = {"status": status, "at": now}
            marks[iid] = mark
            _atomic_write_json(self.marks_json_path, marks)
            self._sync_marks_csv_unlocked(marks)
            return mark

    def delete_mark(self, iid: str) -> bool:
        if not ID_RE.match(iid):
            raise ValueError("invalid settlement id")
        with self._lock:
            marks = self._read_marks_unlocked()
            existed = iid in marks
            if existed:
                del marks[iid]
                _atomic_write_json(self.marks_json_path, marks)
                self._sync_marks_csv_unlocked(marks)
            return existed

    def import_marks(self, incoming: dict) -> dict[str, dict[str, str]]:
        if not isinstance(incoming, dict):
            raise ValueError("marks must be an object")
        with self._lock:
            marks = self._read_marks_unlocked()
            for iid, val in incoming.items():
                if not isinstance(iid, str) or not ID_RE.match(iid) or not isinstance(val, dict):
                    continue
                status = val.get("status")
                if status not in ("filed", "skip"):
                    continue
                at = val.get("at") if isinstance(val.get("at"), str) else ""
                marks[iid] = {"status": status, "at": at}
            _atomic_write_json(self.marks_json_path, marks)
            self._sync_marks_csv_unlocked(marks)
            return marks

    def set_watchlist(self, terms: list[str]) -> list[str]:
        if not isinstance(terms, list) or not all(isinstance(t, str) for t in terms):
            raise ValueError("terms must be a list of strings")
        cleaned: list[str] = []
        seen_lower: set[str] = set()
        for t in terms:
            v = t.strip()
            if v and v.lower() not in seen_lower:
                seen_lower.add(v.lower())
                cleaned.append(v)
        with self._lock:
            _atomic_write_json(self.watchlist_path, {"terms": cleaned})
            return cleaned

    def refresh_from_mirror(self, today: str | None = None) -> dict:
        today_str = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        with self._lock:
            if (self.mirror_dir / ".git").exists():
                res = subprocess.run(
                    ["git", "-C", str(self.mirror_dir), "pull", "--ff-only"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            else:
                self.mirror_dir.parent.mkdir(parents=True, exist_ok=True)
                res = subprocess.run(
                    ["git", "clone", "--depth", "1", DATA_MIRROR_URL, str(self.mirror_dir)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            if res.returncode != 0:
                raise RuntimeError(f"git sync failed: {(res.stderr or res.stdout).strip()}")

            csv_path = self.mirror_dir / "open-settlements.csv"
            if not csv_path.exists():
                raise RuntimeError("open-settlements.csv not found in data mirror")

            prev = self._read_settlements_unlocked() if self.settlements_path.exists() else None
            doc = refresh.build(csv_path.read_text(encoding="utf-8"), prev, today_str)
            _atomic_write_json(self.settlements_path, doc, pretty=False)
            return {"settlements": doc, "summary": refresh.summary(doc)}

    def export_marks_csv(self) -> bytes:
        with self._lock:
            if not self.marks_csv_path.exists():
                self._sync_marks_csv_unlocked(self._read_marks_unlocked())
            return self.marks_csv_path.read_bytes()


def make_handler(store: ClaimsStore, html_path: Path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            # Keep daemon stdout concise
            super().log_message(fmt, *args)

        def _send_json(self, status: int, payload: object) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length") or "0")
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError("request body too large")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            return data

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path in ("/", "/index.html"):
                if not html_path.exists():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "index.html not found"})
                    return
                body = html_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            if path == "/api/state":
                self._send_json(HTTPStatus.OK, store.get_state())
                return

            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if path == "/api/export/marks.csv":
                body = store.export_marks_csv()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="my-marks.csv"')
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_PUT(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path.startswith("/api/marks/"):
                    iid = unquote(path[len("/api/marks/"):])
                    body = self._read_json_body()
                    mark = store.set_mark(iid, body.get("status", ""))
                    self._send_json(HTTPStatus.OK, {"id": iid, "mark": mark})
                    return

                if path == "/api/watchlist":
                    body = self._read_json_body()
                    terms = store.set_watchlist(body.get("terms"))
                    self._send_json(HTTPStatus.OK, {"terms": terms})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except ValueError as e:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)})

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path.startswith("/api/marks/"):
                    iid = unquote(path[len("/api/marks/"):])
                    deleted = store.delete_mark(iid)
                    self._send_json(HTTPStatus.OK, {"id": iid, "deleted": deleted})
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except ValueError as e:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/refresh":
                try:
                    result = store.refresh_from_mirror()
                    self._send_json(HTTPStatus.OK, result)
                except Exception as e:
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(e)})
                return
            if parsed.path == "/api/import/marks":
                try:
                    body = self._read_json_body()
                    marks = store.import_marks(body.get("marks"))
                    self._send_json(HTTPStatus.OK, {"marks": marks})
                except ValueError as e:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
                except Exception as e:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    return Handler


def create_server(host: str, port: int, data_dir: Path | None = None, mirror_dir: Path | None = None, html_path: Path | None = None) -> ThreadingHTTPServer:
    store = ClaimsStore(data_dir or (ROOT_DIR / "my-data"), mirror_dir or (ROOT_DIR / "data-mirror"))
    handler = make_handler(store, html_path or (ROOT_DIR / "index.html"))
    return ThreadingHTTPServer((host, port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Open Settlements local server.")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8765")))
    args = parser.parse_args()
    srv = create_server(args.host, args.port)
    print(f"Open Settlements server listening on http://{args.host}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
