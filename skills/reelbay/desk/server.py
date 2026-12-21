#!/usr/bin/env python3
"""reelbay review desk: one local page for the three human gates.

Usage:  python3 server.py <project-dir> [--port 4880]

Bound to 127.0.0.1. It serves:
  /                         the desk (Plan, Look and Reels tabs)
  /media/<path>             files inside the project (HTTP Range, so video seeks)
  /styles/<path>            the bundled look catalog (reference stills and clips)
  GET  /api/project         everything the desk shows, in one JSON
  POST /api/plan            save plan.json (edited phrases, notes, include/skip)
  POST /api/look            save look/choice.json (the look the user picked) and look/feedback.json
  POST /api/reel/<id>       save reels/<id>/feedback.json (timestamped comments, verdict)
  POST /api/approve/<gate>  plan | look | reel:<id>  -> state.json

The desk never wakes the agent. It writes files; the user says "done" or "approved" in chat and the agent
reads them.
"""
import argparse
import json
import mimetypes
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

UI = Path(__file__).resolve().parent / "ui"
PACK = Path(__file__).resolve().parents[1]
STYLES = PACK / "styles"
REEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/vtt", ".vtt")
mimetypes.add_type("audio/wav", ".wav")
sys.path.insert(0, str(PACK / "scripts"))


def safe_join(root: Path, rel: str) -> Path | None:
    path = (root / unquote(rel)).resolve()
    return path if path == root or root in path.parents else None


def read(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


class Desk(BaseHTTPRequestHandler):
    root: Path = Path(".")

    def log_message(self, fmt, *args):
        sys.stderr.write("[desk] " + fmt % args + "\n")

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path | None):
        if not path or not path.is_file():
            return self.send_error(404)
        size = path.stat().st_size
        start, end = 0, size - 1
        match = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if match and (match[1] or match[2]):
            if match[1]:
                start, end = int(match[1]), int(match[2]) if match[2] else end
            else:
                start = size - int(match[2])
            end = min(end, size - 1)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with path.open("rb") as handle:
            handle.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = handle.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    # ------------------------------------------------------------------ data
    def project(self) -> dict:
        from reelkit import catalog
        root = self.root
        reels = []
        for folder in sorted((root / "reels").glob("*")):
            if not folder.is_dir():
                continue
            script = read(folder / "script.json", {})
            reels.append({
                "id": folder.name, "title": script.get("title", folder.name),
                "final": (folder / "final.mp4").exists(),
                "captions": (folder / "narration" / "captions.vtt").exists(),
                "updated": (folder / "final.mp4").stat().st_mtime if (folder / "final.mp4").exists() else None,
                "feedback": read(folder / "feedback.json", {}), "verify": read(folder / "verify.json", {}),
                "review_notes": read(folder / "review-notes.json", {}),
            })
        looks = catalog()
        for look in looks.values():
            ref = look.get("reference")
            look["reference"] = "/styles/" + str(Path(ref).relative_to(STYLES)) if ref else None
            clip = Path(ref).with_suffix(".mp4") if ref else None
            look["clip"] = "/styles/" + str(clip.relative_to(STYLES)) if clip and clip.exists() else None
        return {
            "name": root.name, "state": read(root / "state.json", {"gates": {}, "reels": {}}),
            "topics": read(root / "book" / "topics.json", {}), "plan": read(root / "plan.json", {}),
            "style": read(root / "style.json", {}), "choice": read(root / "look" / "choice.json", {}),
            "look_feedback": read(root / "look" / "feedback.json", {}),
            "proofs": sorted(str(p.relative_to(root)) for p in (root / "look").glob("*.png")),
            "looks": looks, "reels": reels,
        }

    def approve(self, gate: str) -> dict:
        path = self.root / "state.json"
        state = read(path, {"gates": {"plan": False, "look": False}, "reels": {}, "approved_at": {}})
        if gate in ("plan", "look"):
            state.setdefault("gates", {})[gate] = True
        elif gate.startswith("reel:") and REEL_ID.fullmatch(gate[5:]):
            state.setdefault("reels", {}).setdefault(gate[5:], {})["approved"] = True
        else:
            raise ValueError("unknown gate")
        state.setdefault("approved_at", {})[gate] = time.strftime("%Y-%m-%dT%H:%M:%S")
        write(path, state)
        self.event({"type": "approve", "gate": gate})
        return state

    def event(self, item: dict) -> None:
        item["t"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with (self.root / "events.log").open("a", encoding="utf-8") as log:
            log.write(json.dumps(item) + "\n")

    # ------------------------------------------------------------------ routes
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self.send_file(UI / "index.html")
        if path.startswith("/ui/"):
            return self.send_file(safe_join(UI, path[4:]))
        if path.startswith("/media/"):
            return self.send_file(safe_join(self.root, path[7:]))
        if path.startswith("/styles/"):
            return self.send_file(safe_join(STYLES, path[8:]))
        if path == "/api/project":
            return self.send_json(self.project())
        self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        if length > 4 * 1024 * 1024:
            return self.send_json({"error": "too large"}, 413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self.send_json({"error": "bad json"}, 400)
        try:
            if path == "/api/plan":
                if not isinstance(body, dict) or not isinstance(body.get("reels"), list):
                    raise ValueError("plan needs a reels list")
                write(self.root / "plan.json", body)
                self.event({"type": "save", "file": "plan.json"})
                return self.send_json({"ok": True})
            if path == "/api/look":
                if "choice" in body:
                    write(self.root / "look" / "choice.json", body["choice"])
                if "feedback" in body:
                    write(self.root / "look" / "feedback.json", body["feedback"])
                self.event({"type": "save", "file": "look"})
                return self.send_json({"ok": True})
            if path.startswith("/api/reel/"):
                reel = path.rsplit("/", 1)[1]
                if not REEL_ID.fullmatch(reel) or not (self.root / "reels" / reel).is_dir():
                    raise ValueError("unknown reel")
                write(self.root / "reels" / reel / "feedback.json", body)
                self.event({"type": "save", "file": f"reels/{reel}/feedback.json"})
                return self.send_json({"ok": True})
            if path.startswith("/api/approve/"):
                return self.send_json(self.approve(unquote(path[len("/api/approve/"):])))
        except ValueError as error:
            return self.send_json({"error": str(error)}, 400)
        self.send_error(404)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("--port", type=int, default=4880)
    args = parser.parse_args()
    root = Path(args.project).resolve()
    if not root.is_dir():
        raise SystemExit(f"no project folder at {root}")
    Desk.root = root
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Desk)
    print(f"reelbay desk: http://127.0.0.1:{args.port}/  (project {root})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
