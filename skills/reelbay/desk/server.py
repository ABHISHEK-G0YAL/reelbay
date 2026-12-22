#!/usr/bin/env python3
"""reelbay review desk: one local page for the three human gates.

Usage:  python3 server.py <project-dir> [--port 4880]

Bound to 127.0.0.1. It serves:
  /                         the studio page (style grid, PDF, chapters and reel cards)
  /media/<path>             files inside the project (HTTP Range, so video seeks)
  /styles/<path>            the bundled look catalog (reference stills and clips)
  GET  /api/project         everything the desk shows, in one JSON
  GET  /api/overview        read-only progress from the PDF to every reel's stages (the chapters and reel cards)
  POST /api/plan            save plan.json (edited phrases, notes, include/skip)
  POST /api/look            save look/choice.json (the look the user picked) and look/feedback.json
  POST /api/reel/<id>       save reels/<id>/feedback.json (timestamped comments, verdict)
  POST /api/approve/<gate>  script:<id> | changes:<id> | plan (all waiting scripts) | look | reel:<id>  -> state.json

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
STARTED_CODE = {}  # mtimes of the server's own code at start: the page warns when they change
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

    def overview(self) -> dict:
        """Everything done so far, read from the project files. Read-only: it starts, stops and writes nothing."""
        from plan_rules import chapter_batches
        root = self.root
        state = read(root / "state.json", {"gates": {}, "reels": {}})
        topics = read(root / "book" / "topics.json", {})
        review = read(root / "review-script.json", {})
        plans = {}
        for path in sorted((root / "plans").glob("*.json")):
            plans[path.stem] = read(path, {}).get("reels", [])
        current = read(root / "plan.json", {})
        if current.get("chapter"):
            plans[current["chapter"]] = current.get("reels", [])
        chapters = []
        for chapter in topics.get("chapters", []):
            cid = chapter.get("id")
            info = state.get("chapters", {}).get(cid, {})
            words = sum(len(s["text"].split()) for node in [chapter, *chapter.get("children", [])]
                        for s in node.get("source", []))
            entry = {"id": cid, "number": chapter.get("number"), "title": chapter.get("title"),
                     "page_index": chapter.get("page_index"), "words": words, "current": cid == state.get("chapter"),
                     "started_at": info.get("started_at"), "batches": [], "reels": []}
            if cid in plans or info:
                for number, batch in enumerate(chapter_batches(chapter), 1):
                    folder = root / "chapters" / cid / f"batch-{number}"
                    estimates = read(folder / "estimates.json", {})
                    entry["batches"].append({
                        "number": number, "laid_out": number <= info.get("planned_batches", 0),
                        "topics": [{"id": t["id"], "title": t["title"], "blocks": [t["blocks"][0]["id"], t["blocks"][-1]["id"]],
                                    "pages": [t["blocks"][0]["page_index"], t["blocks"][-1]["page_index"]],
                                    "words": sum(len(b["text"].split()) for b in t["blocks"]),
                                    "seconds": estimates.get(t["id"])} for t in batch],
                        "working": (folder / "working.json").exists(), "layout": read(folder / "layout.json", {}),
                    })
            for reel in plans.get(cid, []):
                entry["reels"].append(self.reel_stages(reel, state, review))
            chapters.append(entry)
        style = read(root / "style.json", {})
        stale = any(path.stat().st_mtime != mtime for path, mtime in STARTED_CODE.items() if path.exists())
        return {
            "stale": stale, "name": root.name, "book": topics.get("title", ""), "method": topics.get("method", ""),
            "pdf": "book/original.pdf" if (root / "book" / "original.pdf").exists() else None,
            "gates": state.get("gates", {}), "chapter": state.get("chapter"), "chapters": chapters,
            "look": {"name": style.get("name"), "locked": bool(state.get("gates", {}).get("look")),
                     "choice": read(root / "look" / "choice.json", {}),
                     "proofs": sorted(str(p.relative_to(root)) for p in (root / "look").glob("*.png"))},
            "activity": self.activity(), "events": self.events(),
        }

    def reel_stages(self, reel: dict, state: dict, review: dict) -> dict:
        root, rid = self.root, reel["id"]
        folder = root / "reels" / rid
        phrases = reel.get("script", {}).get("phrases", [])
        words = sum(len(p.split()) for p in phrases)
        verdict = review.get("reels", {}).get(rid)
        alignment = read(folder / "narration" / "alignment.json", {})
        scene_plan = read(folder / "scene-plan.json", {})
        scenes = []
        for scene in sorted(folder.glob("scene-*/"), key=lambda p: int(p.name.split("-")[1]) if p.name.split("-")[1].isdigit() else 0):
            rv = read(scene / "review.json", {})
            stills = sorted(str(p.relative_to(root)) for p in (scene / "stills").glob("still-*.png")) \
                or sorted(str(p.relative_to(root)) for p in (scene / "stills").glob("*.png"))
            scenes.append({"name": scene.name, "timing": (scene / "timing.json").exists(),
                           "still": rv.get("still", {}).get("verdict"), "motion": rv.get("motion", {}).get("verdict"),
                           "verdict": rv.get("verdict"), "preview": (scene / "preview.mp4").exists(),
                           "stills": stills[-3:], "sheets": sorted(str(p.relative_to(root)) for p in (scene / "sheets").glob("*.png"))[:4]})
        final = folder / "final.mp4"
        verify = read(folder / "verify.json", {})
        approved = bool(state.get("reels", {}).get(rid, {}).get("approved"))
        shots_passed = sum(1 for s in scenes if s["verdict"] == "pass")
        def status(done, started=False):
            return "done" if done else "held" if started else "todo"
        stages = [
            ("Script", status(bool(phrases)), f"{len(phrases)} lines · {words} words ≈ {words * 0.4:.0f} s" if phrases else ""),
            ("Review", "done" if verdict and verdict.get("verdict") == "pass" else "notes" if verdict else "todo",
             (verdict or {}).get("verdict", "")),
            ("Voice", status(bool(alignment)),
             f"{alignment['duration_seconds']:.1f} s · {len(alignment.get('phrases', []))} cues"
             if isinstance(alignment.get("duration_seconds"), (int, float)) else ""),
            ("Scenes", status(bool(scene_plan)), f"{len(scene_plan.get('scenes', []))} scenes" if scene_plan else ""),
            ("Shots", status(bool(scenes) and shots_passed == len(scenes), bool(scenes)),
             f"{shots_passed} of {len(scenes)} passed" if scenes else ""),
            ("Edit", status((folder / "master" / "preview.mp4").exists()), ""),
            ("Final", status(final.exists() and bool(verify), final.exists()), "checked" if verify else ""),
        ]
        media = lambda p: str(p.relative_to(root)) if p.exists() else None
        return {"id": rid, "title": reel.get("title"), "batch": reel.get("batch"), "objective": reel.get("objective"),
                "why": reel.get("why"), "topic_ids": reel.get("topic_ids", []), "kind": "merge" if reel.get("merge") else "split" if reel.get("split") else "keep",
                "target": reel.get("target_seconds"), "include": reel.get("include", True), "notes": reel.get("notes", ""),
                "blocks": [reel["source"][0].get("block_id"), reel["source"][-1].get("block_id")] if reel.get("source") else None,
                "pages": [reel["source"][0]["page_index"], reel["source"][-1]["page_index"]] if reel.get("source") else None,
                "phrases": phrases, "visuals": reel.get("visuals", []), "review": verdict,
                "review_round": review.get("round") if verdict else None,
                "stages": [{"name": n, "status": s, "detail": d} for n, s, d in stages],
                "narration": media(folder / "narration" / "narration.wav"),
                "captions": media(folder / "narration" / "captions.vtt"), "scenes": scenes,
                "final": media(final), "verify": verify, "approved": approved,
                "scene_plan": scene_plan, "master": media(folder / "master" / "preview.mp4"),
                "script_state": state.get("reels", {}).get(rid, {}).get("script"),
                "editable": not (folder / "script.json").exists()
                and state.get("reels", {}).get(rid, {}).get("script") != "approved",
                "feedback": read(folder / "feedback.json", {}), "review_notes": read(folder / "review-notes.json", {}),
                "poster": next((s["stills"][-1] for s in scenes if s["stills"]), None),
                "updated": final.stat().st_mtime if final.exists() else None}

    def activity(self, limit: int = 40) -> list[dict]:
        """The most recently changed project files: what the agent has been doing, newest first."""
        files = []
        for path in self.root.rglob("*"):
            if path.is_file() and not path.name.startswith(".") and "node_modules" not in path.parts:
                try:
                    files.append((path.stat().st_mtime, path))
                except OSError:
                    pass
        files.sort(reverse=True)
        return [{"t": t, "path": str(p.relative_to(self.root))} for t, p in files[:limit]]

    def events(self, limit: int = 40) -> list[dict]:
        try:
            lines = (self.root / "events.log").read_text(encoding="utf-8").splitlines()[-limit:]
        except OSError:
            return []
        out = []
        for line in reversed(lines):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        return out

    def approve(self, gate: str) -> dict:
        path = self.root / "state.json"
        state = read(path, {"gates": {"plan": False, "look": False}, "reels": {}, "approved_at": {}})
        state.setdefault("gates", {}); state.setdefault("reels", {})
        if gate == "plan" or (gate.partition(":")[0] in ("script", "changes") and REEL_ID.fullmatch(gate.partition(":")[2])):
            from reelkit import Fail, decide_script
            try:
                decide_script(self.root, state, gate, time.strftime("%Y-%m-%dT%H:%M:%S"))
            except Fail as error:
                raise ValueError(str(error))
            write(path, state)
            self.event({"type": "changes" if gate.startswith("changes:") else "approve", "gate": gate})
            return state
        if gate == "look":
            state["gates"][gate] = True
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
        if path == "/api/overview":
            return self.send_json(self.overview())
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
    for path in (Path(__file__).resolve(), PACK / "scripts" / "reelkit.py", PACK / "scripts" / "plan_rules.py"):
        STARTED_CODE[path] = path.stat().st_mtime
    ThreadingHTTPServer.request_queue_size = 128  # the style grid asks for ~60 images at once
    ThreadingHTTPServer.daemon_threads = True
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Desk)
    print(f"reelbay desk: http://127.0.0.1:{args.port}/  (project {root})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
