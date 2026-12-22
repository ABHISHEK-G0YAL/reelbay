#!/usr/bin/env python3
"""reelkit: the reelbay command-line tools (render, inspect, time and assemble vertical reels).

Every command works on plain files in a reels project; the coding agent is the writer, director,
animator and editor, and this tool only renders, measures and checks.

  doctor                              what is installed, and what each step needs
  init <project>                      create the project folders and state.json
  status <project>                    gates, reels and what each reel has so far
  approve <project> <gate>            record a human decision: script:<id> | plan (every waiting script) | look |
                                      reel:<id> | changes:<id> (the user asked for changes to that script)
  promote <project>                   copy every approved script that has no reel folder yet to reels/<id>/script.json
  reopen <project> <id>               after revising a script the user asked to change: back to waiting for them
  chapter <project> [<id>|next]       list chapters and progress, or start the next one (one chapter at a time)
  batch <project> [<n>]               the current chapter's planning batches; write batch n's numbered blocks
  layout <project> <n>                time the working narrations; check layout.json; put batch n's reels in plan.json
  scriptcheck <project>               check every drafted script in plan.json (phrases, length, no page talk)
  styles [--json]                     list the 55 looks (+ Custom)
  look <project> <id> | --custom TEXT [--ref IMG]...   lock the book look in style.json
  pdftext <book.pdf> <out.json>       page text, when pdf_topics.py finds no headings
  timing <reel-dir>                   check scene-plan.json against the narration; write scene-N/timing.json
  starter <scene-dir> <action> --frame F   seed scene-N/index.html from an editable motion starter
  still <scene-dir|master-dir> --frame F [--compare REF.png] [--no-captions]
  preview <scene-dir>                 render the shot (HyperFrames or Manim): preview.mp4, sheets, audit.json
  motion <video> --frame F            six consecutive frames around F, as one strip PNG
  master <reel-dir> [--scaffold]      render the master edit, mux narration + captions, verify final.mp4
"""

from __future__ import annotations

import sys as _sys, pathlib as _pathlib  # noqa: E401
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import _env  # noqa: E402,F401  (restart under the reelbay Python env if one is set up)

import argparse
from fractions import Fraction
from hashlib import sha256
from html.parser import HTMLParser
from importlib.util import find_spec
import json
from math import ceil
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory, TemporaryFile
import time

HERE = Path(__file__).resolve().parent
PACK = HERE.parent                                   # the reelbay skill folder
RENDERER = PACK / "renderer"
STYLES = PACK / "styles"
sys.path.insert(0, str(HERE))

WIDTH, HEIGHT, FPS = 720, 1280, 30
WORKER_TIMEOUT = 600
MAX_FILES, MAX_FILE_BYTES = 16, 96_000
MAX_VIDEO_BYTES = 128 * 1024 * 1024
SOURCE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,45}\.(html|css|js|svg)")
SUPPLIED = ("gsap.min.js", "reel-motion.js")
PLACEHOLDER = re.compile(r"__[A-Z][A-Z_]+__")
MAX_VISUAL_HOLD_SECONDS, MAX_SHOT_SECONDS, MAX_SCENES = 3.0, 8.0, 12
STARTERS = {"artifact-reveal": "archive-collage", "matched-comparison": "dark-editorial",
            "process-trace": "stick-figure-explainer", "cause-effect": "cel-cutscene"}
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
MAC_SANDBOX = "/usr/bin/sandbox-exec"
MANIM_PROFILE = """
(version 1)
(deny default)
(import "system.sb")
(deny network*)
(deny process-fork)
(allow process-exec (literal (param "PYTHON")))
(allow sysctl-read)
(allow file-read-metadata)
(allow file-read*
    (subpath "/System/Library") (subpath "/usr/lib")
    (subpath "/opt/homebrew/Cellar") (subpath "/opt/homebrew/lib")
    (subpath "/opt/homebrew/opt") (subpath "/opt/homebrew/etc/fonts")
    (subpath (param "RUNTIME")) (subpath (param "PACKAGES")) (subpath (param "WORK"))
    (literal "/dev/null") (literal "/dev/urandom"))
(allow file-write* (subpath (param "WORK")) (literal "/dev/null"))
"""


class Fail(SystemExit):
    def __init__(self, message: str):
        super().__init__(f"reelkit: {message}")


# ----------------------------------------------------------------------------- files and toolchain
def load(path: Path, default=None):
    path = Path(path)
    if not path.exists():
        if default is not None:
            return default
        raise Fail(f"missing {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data) -> None:
    from jsonio import save_json
    save_json(Path(path), data)


def node_modules() -> Path:
    """$REELBAY_NODE_MODULES, then the one setup.py recorded, then ~/.reelbay/renderer, then renderer/ here."""
    configured = os.environ.get("REELBAY_NODE_MODULES")
    if configured:
        return Path(configured).expanduser().resolve()
    home = Path(os.environ.get("REELBAY_HOME", Path.home() / ".reelbay")).expanduser()
    try:
        recorded = json.loads((home / "config.json").read_text()).get("node_modules")
    except (OSError, ValueError):
        recorded = None
    for candidate in (recorded, home / "renderer" / "node_modules"):
        if candidate and (Path(candidate) / "playwright-core").is_dir():
            return Path(candidate)
    return RENDERER / "node_modules"


def gsap_path() -> Path | None:
    nm = node_modules()
    for candidate in [nm / "gsap" / "dist" / "gsap.min.js",
                      *sorted(nm.glob("hyperframes/dist/vendor/npm/gsap@*/dist/gsap.min.js"), reverse=True)]:
        if candidate.is_file():
            return candidate
    return None


def chrome_path() -> str | None:
    for configured in (os.environ.get("REELBAY_CHROME"), os.environ.get("HYPERFRAMES_BROWSER_PATH")):
        if configured:
            return configured if os.access(configured, os.X_OK) else None
    if os.access(MAC_CHROME, os.X_OK):
        return str(MAC_CHROME)
    return shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chromium") \
        or shutil.which("chromium-browser")


def renderer_command() -> list[str]:
    node, ffmpeg, chrome, gsap = shutil.which("node"), shutil.which("ffmpeg"), chrome_path(), gsap_path()
    playwright = node_modules() / "playwright-core"
    missing = [name for name, ok in (("node", node), ("ffmpeg", ffmpeg), ("ffprobe", shutil.which("ffprobe")),
                                     ("Chrome or Chromium", chrome), ("gsap", gsap),
                                     ("playwright-core", (playwright / "index.mjs").is_file())) if not ok]
    if missing:
        raise Fail("the shot renderer needs " + ", ".join(missing) + ". Run `reelkit.py doctor`.")
    return [node, str(RENDERER / "render_native.mjs"), chrome, ffmpeg, str(gsap), str(playwright)]


def manim_ready() -> str | None:
    if sys.platform != "darwin" or not os.access(MAC_SANDBOX, os.X_OK):
        return "Manim runs only inside the macOS sandbox worker; author the shot in HyperFrames SVG instead"
    if not find_spec("manim"):
        return "Manim Community is not installed for this Python"
    return None


def cmd_doctor(_args) -> None:
    def row(ok, name, note=""):
        print(f"  [{'ok' if ok else '--'}] {name}{'  ' + note if note else ''}")
    print("Core (every step):")
    row(sys.version_info >= (3, 10), f"python {sys.version.split()[0]}", sys.executable)
    for tool in ("ffmpeg", "ffprobe"):
        row(shutil.which(tool), tool)
    print("Topics from a PDF (pdf_topics.py):")
    for module in ("pypdf", "pypdfium2", "pydantic"):
        row(find_spec(module), module)
    print("Narration (narrate.py, Apple silicon):")
    for module in ("mlx_audio", "huggingface_hub", "numpy"):
        row(find_spec(module), module)
    print("Shots and master edit (HyperFrames/GSAP in headless Chrome):")
    row(shutil.which("node"), "node", "(22 or newer)")
    row(chrome_path(), "Chrome/Chromium", chrome_path() or "set REELBAY_CHROME=/path/to/chrome")
    row((node_modules() / "playwright-core" / "index.mjs").is_file(), "playwright-core", str(node_modules()))
    row(gsap_path(), "gsap", str(gsap_path() or ""))
    for module in ("numpy", "PIL"):
        row(find_spec(module), module)
    print("Manim shots (optional, macOS):")
    reason = manim_ready()
    row(reason is None, "manim + sandbox-exec", reason or "")
    print("\nInstall what is missing (ask the user first):\n"
          f"  python3 {HERE / 'setup.py'} check      # then: setup.py install all-missing (or reuse <existing env>)")


# ----------------------------------------------------------------------------- project state
GATES = ("plan", "look")


def state_path(project: Path) -> Path:
    return Path(project) / "state.json"


def read_state(project: Path) -> dict:
    return load(state_path(project), {"gates": {gate: False for gate in GATES}, "reels": {}, "approved_at": {}})


def cmd_init(args) -> None:
    project = Path(args.project)
    for folder in ("reels", "look"):  # book/ is created by pdf_topics.py, which wants a new folder
        (project / folder).mkdir(parents=True, exist_ok=True)
    if not state_path(project).exists():
        save(state_path(project), read_state(project))
    print(f"{project}: ready (look/, reels/, state.json); next: pdf_topics.py <book.pdf> {project}/book")


def reel_dirs(project: Path) -> list[Path]:
    return sorted(path for path in (Path(project) / "reels").glob("*") if path.is_dir())


def cmd_status(args) -> None:
    project = Path(args.project)
    state = read_state(project)
    plan = load(project / "plan.json", {})
    style = load(project / "style.json", {})
    print(f"project {project.resolve()}")
    print(f"  book       {'topics.json' if (project / 'book' / 'topics.json').exists() else '-'}")
    book = chapters(project)
    if book:
        current = state.get("chapter")
        title = next((c["title"] for c in book if c["id"] == current), "-")
        done = sum(chapter_done(project, state, c["id"]) for c in book)
        print(f"  chapter    {current or '-'} {title}   ({done} of {len(book)} chapters finished)")
        if current and chapter_done(project, state, current):
            print(f"  chapter {current} is finished: ask the user (yes/no) whether to start the next chapter")
    included = [r for r in plan.get("reels", []) if r.get("include", True)]
    waiting = waiting_scripts(project, state)
    changes = [r["id"] for r in included if state["reels"].get(r["id"], {}).get("script") == "changes"]
    print(f"  scripts    {len(included) - len(waiting)}/{len(included)} approved"
          f"{'   changes asked: ' + ', '.join(changes) if changes else ''}"
          f"{'   waiting: ' + str(len(waiting) - len(changes)) if len(waiting) > len(changes) else ''}")
    unpromoted = [r["id"] for r in included if state["reels"].get(r["id"], {}).get("script") == "approved"
                  and not (project / "reels" / r["id"] / "script.json").exists()]
    if unpromoted:
        print(f"  approved, not promoted yet: {', '.join(unpromoted)}   (reelkit promote)")
    print(f"  look       {style.get('name', '-')}   gate: {'APPROVED' if state['gates'].get('look') else 'open'}")
    for reel in reel_dirs(project):
        scenes = sorted(reel.glob("scene-*/"))
        has = [name for name, ok in (
            ("script", (reel / "script.json").exists()),
            ("narration", (reel / "narration" / "alignment.json").exists()),
            ("scene-plan", (reel / "scene-plan.json").exists()),
            (f"{sum((s / 'review.json').exists() and load(s / 'review.json').get('verdict') == 'pass' for s in scenes)}"
             f"/{len(scenes)} shots passed", bool(scenes)),
            ("final.mp4", (reel / "final.mp4").exists()),
        ) if ok]
        gate = state["reels"].get(reel.name, {}).get("approved")
        print(f"  reel {reel.name:<28} {', '.join(has) or '-'}   gate: {'APPROVED' if gate else 'open'}")
    feedback = project / "look" / "feedback.json"
    if feedback.exists():
        print(f"  look feedback waiting: {feedback}")
    for reel in reel_dirs(project):
        if (reel / "feedback.json").exists() and not state["reels"].get(reel.name, {}).get("approved"):
            print(f"  reel feedback waiting: {reel / 'feedback.json'}")


def chapters(project: Path) -> list[dict]:
    """Top-level entries of book/topics.json: reelbay works through the book one chapter at a time."""
    return load(Path(project) / "book" / "topics.json", {}).get("chapters", [])


def chapter_reels(project: Path, chapter_id: str) -> list[str]:
    return [reel.name for reel in reel_dirs(project)
            if load(reel / "script.json", {}).get("chapter") == chapter_id]


def chapter_done(project: Path, state: dict, chapter_id: str) -> bool:
    """Every planning batch was laid out, and every reel made from the chapter is approved."""
    info = state.get("chapters", {}).get(chapter_id, {})
    if info.get("batches") is None or info.get("planned_batches", 0) < info["batches"]:
        return False
    reels = chapter_reels(project, chapter_id)
    return bool(reels) and all(state["reels"].get(r, {}).get("approved") for r in reels)


def current_chapter(project: Path, state: dict) -> dict:
    current = state.get("chapter")
    if not current:
        raise Fail("no current chapter: run `reelkit chapter <project> <id>` first")
    return next(c for c in chapters(project) if c["id"] == current)


def batch_dir(project: Path, chapter_id: str, number: int) -> Path:
    return Path(project) / "chapters" / chapter_id / f"batch-{number}"


def cmd_batch(args) -> None:
    from plan_rules import chapter_batches
    project = Path(args.project)
    state = read_state(project)
    chapter = current_chapter(project, state)
    batches = chapter_batches(chapter)
    info = state.setdefault("chapters", {}).setdefault(chapter["id"], {})
    info["batches"] = len(batches)
    save(state_path(project), state)
    number = args.n or min(info.get("planned_batches", 0) + 1, len(batches))
    if not 1 <= number <= len(batches):
        raise Fail(f"{chapter['id']} has {len(batches)} batches")
    folder = batch_dir(project, chapter["id"], number)
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "source.json", {"chapter": chapter["id"], "batch": number, "topics": batches[number - 1]})
    print(f"{chapter['id']} {chapter['title']}: {len(batches)} planning batches, "
          f"{info.get('planned_batches', 0)} laid out")
    for index, batch in enumerate(batches, 1):
        mark = "<- this one" if index == number else ""
        print(f"  batch {index}: " + ", ".join(
            f"{t['id']} blocks {t['blocks'][0]['id']}-{t['blocks'][-1]['id']} "
            f"p.{t['blocks'][0]['page_index'] + 1}-{t['blocks'][-1]['page_index'] + 1} "
            f"({sum(len(b['text'].split()) for b in t['blocks'])} words)" for t in batch) + f" {mark}")
    print(f"\nwrote {folder / 'source.json'}; next: write working.json there, then `reelkit layout`")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-") or "reel"


def cmd_layout(args) -> None:
    from plan_rules import (EFFECTIVE_WPM, MERGE_BELOW_SECONDS, max_episodes, resolve_layout, spoken_seconds)
    project = Path(args.project)
    state = read_state(project)
    chapter = current_chapter(project, state)
    folder = batch_dir(project, chapter["id"], args.n)
    batch = load(folder / "source.json")["topics"]
    working = load(folder / "working.json") if (folder / "working.json").exists() else None
    if working is None:
        raise Fail(f"write {folder / 'working.json'} first: {{\"<topic id>\": \"working narration\", ...}}")
    estimates = {t["id"]: round(spoken_seconds(working.get(t["id"], "")), 1) for t in batch}
    print(f"working narrations at {EFFECTIVE_WPM} wpm:")
    for t in batch:
        print(f"  {t['id']:<9} {estimates[t['id']]:>6.1f}s  max_episodes {max_episodes(estimates[t['id']])}"
              f"{'  can_merge_forward' if estimates[t['id']] < MERGE_BELOW_SECONDS else ''}   {t['title']}")
    if any(not working.get(t["id"], "").strip() for t in batch):
        raise Fail("every topic needs a working narration")
    layout = load(folder / "layout.json") if (folder / "layout.json").exists() else None
    if layout is None:
        print(f"\nnext: write {folder / 'layout.json'} ({{\"reels\": [{{title, objective, rationale, block_ids}}]}})")
        return
    try:
        reels = resolve_layout(layout["reels"], batch, estimates)
    except (ValueError, KeyError, TypeError) as error:
        raise Fail(f"layout rejected: {error}")
    plan = load(project / "plan.json", {"book": load(project / "book" / "topics.json", {}).get("title", ""),
                                        "chapter": chapter["id"], "reels": []})
    if plan.get("chapter") != chapter["id"]:
        raise Fail(f"plan.json belongs to {plan.get('chapter')}; start this chapter with `reelkit chapter`")
    kept = [r for r in plan["reels"] if r.get("batch") != args.n]
    first = 1 + sum(1 for r in kept if r.get("batch", 0) < args.n)
    new = []
    for offset, reel in enumerate(reels):
        new.append({"id": f"{chapter['id']}-{first + offset:02d}-{slug(reel['title'])}", "chapter": chapter["id"],
                    "batch": args.n, "title": reel["title"], "topic_ids": reel["topic_ids"],
                    "objective": reel["objective"], "why": reel["rationale"],
                    "merge": reel["merge"], "split": reel["split"], "target_seconds": reel["target_seconds"],
                    "source": [{"topic_id": b["topic_id"], "block_id": b["block_id"], "page_index": b["page_index"],
                                "text": b["text"]} for b in reel["source"]],
                    "script": {"phrases": []}, "visuals": [], "include": True, "notes": ""})
    plan["reels"] = sorted(kept + new, key=lambda r: (r.get("batch", 0), r["id"]))
    save(project / "plan.json", plan)
    save(folder / "estimates.json", estimates)
    info = state.setdefault("chapters", {}).setdefault(chapter["id"], {})
    info["planned_batches"] = max(info.get("planned_batches", 0), args.n)
    state["gates"]["plan"] = False
    save(state_path(project), state)
    print(f"\nbatch {args.n}: {len(new)} reels in plan.json")
    for reel in new:
        kind = "merge" if reel["merge"] else "split" if reel["split"] else "keep"
        blocks = [b["block_id"] for b in reel["source"]]
        print(f"  {reel['id']:<44} {kind:<5} blocks {blocks[0]}-{blocks[-1]}  target {reel['target_seconds']}s")


def cmd_scriptcheck(args) -> None:
    from plan_rules import check_script
    project = Path(args.project)
    state = read_state(project)
    plan = load(project / "plan.json")
    bad = 0
    for reel in plan["reels"]:
        if state["reels"].get(reel["id"], {}).get("script") == "approved" or (project / "reels" / reel["id"]).exists():
            continue
        result = check_script(reel.get("script", {}).get("phrases", []), reel.get("visuals", []),
                              reel["target_seconds"])
        bad += bool(result["problems"])
        print(f"  {'--' if result['problems'] else 'ok'}  {reel['id']:<44} {result['words']} words "
              f"{result['seconds']}s / {reel['target_seconds']}s" + "".join(f"\n        {p}" for p in result["problems"]))
    raise SystemExit(1 if bad else 0)


def cmd_chapter(args) -> None:
    project = Path(args.project)
    state = read_state(project)
    book = chapters(project)
    if not book:
        raise Fail("no book/topics.json chapters yet: run book setup first")
    ids = [c["id"] for c in book]
    current = state.get("chapter")
    if not args.id:
        for c in book:
            mark = ("done" if chapter_done(project, state, c["id"]) else
                    "current" if c["id"] == current else "")
            print(f"  {c['id']:<8} {c.get('number', ''):>3}. {c['title']:<52} {mark}")
        nxt = next((i for i in ids if not chapter_done(project, state, i)), None)
        print(f"\ncurrent: {current or '-'}   next to make: {nxt or 'none, the book is finished'}")
        return
    target = args.id
    if target == "next":
        target = next((i for i in ids if not chapter_done(project, state, i)), None)
        if not target:
            raise Fail("every chapter is finished")
    if target not in ids:
        raise Fail(f"unknown chapter {target!r}: one of {', '.join(ids)}")
    if current and current != target and not chapter_done(project, state, current) and not args.force:
        raise Fail(f"chapter {current} is not finished (every reel approved); use --force to switch anyway")
    if current and current != target and (project / "plan.json").exists():
        archive = project / "plans" / f"{current}.json"
        archive.parent.mkdir(exist_ok=True)
        (project / "plan.json").replace(archive)
        print(f"archived the {current} plan to {archive}")
    if current != target:
        state["gates"]["plan"] = False  # gate 1 reopens for every chapter; the look stays locked
    state["chapter"] = target
    state.setdefault("chapters", {}).setdefault(target, {})["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    save(state_path(project), state)
    title = next(c["title"] for c in book if c["id"] == target)
    print(f"current chapter: {target} {title}; next: plan and script it (reel-plan)")


def waiting_scripts(project: Path, state: dict) -> list[str]:
    """Included reels of plan.json whose script the user has not approved yet (per-script gate 1)."""
    plan = load(Path(project) / "plan.json", {})
    return [r["id"] for r in plan.get("reels", []) if r.get("include", True)
            and state["reels"].get(r["id"], {}).get("script") != "approved"
            and not (Path(project) / "reels" / r["id"] / "script.json").exists()]


def decide_script(project: Path, state: dict, gate: str, stamp: str) -> list[str]:
    """Apply script:<id>, changes:<id> or plan (all waiting) to state; returns the reel ids it touched."""
    plan_ids = {r["id"] for r in load(Path(project) / "plan.json", {}).get("reels", [])}
    kind, _, reel = gate.partition(":")
    ids = ([rid for rid in waiting_scripts(project, state) if state["reels"].get(rid, {}).get("script") != "changes"]
           if gate == "plan" else [reel])
    for rid in ids:
        if rid not in plan_ids:
            raise Fail(f"{rid!r} is not a reel of plan.json")
        entry = state["reels"].setdefault(rid, {})
        entry["script"] = "changes" if kind == "changes" else "approved"
        state.setdefault("approved_at", {})[f"{'changes' if kind == 'changes' else 'script'}:{rid}"] = stamp
    state["gates"]["plan"] = not waiting_scripts(project, state)  # open while any script still waits
    return ids


def cmd_approve(args) -> None:
    project = Path(args.project)
    state = read_state(project)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    if args.gate == "plan" or args.gate.startswith(("script:", "changes:")):
        ids = decide_script(project, state, args.gate, stamp)
        save(state_path(project), state)
        verb = "changes asked for" if args.gate.startswith("changes:") else "script approved"
        print("\n".join(f"{verb}: {rid}" for rid in ids) or "no script was waiting")
        print("next: reelkit promote <project>, then take the approved reels on" if not args.gate.startswith("changes:")
              else "next: revise that script, review it again, then reelkit reopen <project> <id>")
        return
    if args.gate == "look":
        state["gates"]["look"] = True
    elif args.gate.startswith("reel:"):
        state["reels"].setdefault(args.gate[5:], {})["approved"] = True
    else:
        raise Fail("gate is script:<id>, changes:<id>, plan, look or reel:<id>")
    state.setdefault("approved_at", {})[args.gate] = stamp
    save(state_path(project), state)
    print(f"approved {args.gate} at {stamp}")


def cmd_promote(args) -> None:
    project = Path(args.project)
    state = read_state(project)
    moved = []
    for reel in load(project / "plan.json", {}).get("reels", []):
        target = project / "reels" / reel["id"] / "script.json"
        if reel.get("include", True) and state["reels"].get(reel["id"], {}).get("script") == "approved" and not target.exists():
            save(target, reel)
            moved.append(reel["id"])
    print("\n".join(f"reels/{rid}/script.json" for rid in moved) or "nothing new to promote")


def cmd_reopen(args) -> None:
    project = Path(args.project)
    state = read_state(project)
    entry = state["reels"].get(args.id, {})
    if entry.get("script") != "changes":
        raise Fail(f"{args.id}: the user did not ask for changes to this script")
    entry.pop("script")
    state["gates"]["plan"] = False
    save(state_path(project), state)
    print(f"{args.id}: revised, waiting for the user again")


# ----------------------------------------------------------------------------- looks
def catalog() -> dict[str, dict]:
    looks = {}
    for key, entry in load(STYLES / "catalog" / "presets.json").items():
        family = "vox" if key.startswith("vox-") else "manim" if key == "manim-visual-proof" else "reels"
        reference = STYLES / "catalog" / "references" / f"{key}.png"
        looks[key] = {**entry, "id": key, "family": family, "reference": str(reference) if reference.exists() else None}
    for key, entry in load(STYLES / "anidoodle" / "references" / "presets.json").items():
        reference = STYLES / "anidoodle" / "references" / f"{key}.png"
        looks[key] = {**entry, "id": key, "family": "anidoodle", "reference": str(reference) if reference.exists() else None}
    return looks


CRAFT = {"reels": ["craft-styles"], "vox": ["craft-styles", "craft-vox"], "manim": ["craft-styles", "craft-manim"],
         "anidoodle": ["craft-anidoodle"], "custom": ["craft-styles"]}


def cmd_styles(args) -> None:
    looks = catalog()
    if args.json:
        print(json.dumps(looks, indent=1))
        return
    for family in ("reels", "vox", "manim", "anidoodle"):
        print(f"{family}:")
        for key, look in looks.items():
            if look["family"] == family:
                print(f"  {key:<36} {look['name']}: {look.get('summary', '')}")
    print("custom:\n  --custom 'written direction' --ref still1.png [--ref still2.png]")


def cmd_look(args) -> None:
    project = Path(args.project)
    if args.custom:
        refs = [str(Path(ref).resolve()) for ref in args.ref]
        style = {"id": "custom", "name": "Custom", "family": "custom", "direction": args.custom, "references": refs}
    else:
        looks = catalog()
        if args.id not in looks:
            raise Fail(f"unknown look {args.id!r}; see `reelkit.py styles`")
        look = looks[args.id]
        style = {**look, "references": [look["reference"]] if look["reference"] else []}
        style.pop("reference", None)
    style["craft_skills"] = ["craft-editorial", "craft-look-proof", "craft-liveliness", "craft-hyperframes",
                             *CRAFT[style["family"]]]
    style["locked_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    save(project / "style.json", style)
    print(json.dumps(style, indent=1))


# ----------------------------------------------------------------------------- timing
def cue_words(alignment: dict) -> list[list[dict]]:
    phrases, groups, index = alignment["phrases"], [[] for _ in alignment["phrases"]], 0
    for word in alignment.get("words", []):
        while index + 1 < len(phrases) and word["start"] >= phrases[index + 1]["start"] - 1e-3:
            index += 1
        groups[index].append(word)
    return groups


def frame_count(alignment: dict) -> int:
    return ceil(alignment["duration_seconds"] * FPS)


def cue_frame(alignment: dict, cue: int) -> int:
    return ceil(alignment["phrases"][cue - 1]["start"] * FPS) if cue else 0


def scene_spans(plan: dict, alignment: dict) -> list[tuple[int, int]]:
    starts = [0, *(cue_frame(alignment, scene["first_cue"]) for scene in plan["scenes"][1:])]
    ends = [*starts[1:], frame_count(alignment)]
    return list(zip(starts, ends))


def cmd_timing(args) -> None:
    reel = Path(args.reel)
    alignment = load(reel / "narration" / "alignment.json")
    plan = load(reel / "scene-plan.json")
    phrases, words, total = alignment["phrases"], cue_words(alignment), alignment["duration_seconds"]
    scenes = plan.get("scenes", [])
    errors: list[str] = []
    instants = sorted({0.0, *(p["start"] for p in phrases), *(w["start"] for w in alignment.get("words", [])), total})
    limit = max(MAX_VISUAL_HOLD_SECONDS, *(b - a for a, b in zip(instants, instants[1:])))
    if not 1 <= len(scenes) <= MAX_SCENES:
        raise Fail(f"scene-plan.json needs 1–{MAX_SCENES} scenes")
    firsts = [scene.get("first_cue") for scene in scenes]
    if firsts[0] != 1 or any(not isinstance(c, int) or not 1 <= c <= len(phrases) for c in firsts) \
            or firsts != sorted(set(firsts)):
        raise Fail(f"scene first_cue values must start at 1 and strictly increase within 1–{len(phrases)}: {firsts}")
    spans = scene_spans(plan, alignment)
    beat_times = [0.0]
    print(f"{reel.name}: {total:.2f}s, {len(phrases)} cues, {frame_count(alignment)} frames; hold limit {limit:.1f}s")
    for number, (scene, (first, end)) in enumerate(zip(scenes, spans), 1):
        last_cue = firsts[number] - 1 if number < len(scenes) else len(phrases)
        renderer = scene.get("renderer", "hyperframes")
        if renderer not in ("hyperframes", "manim"):
            errors.append(f"scene {number}: renderer must be hyperframes or manim")
        if last_cue > scene["first_cue"] and (end - first) / FPS > MAX_SHOT_SECONDS:
            errors.append(f"scene {number}: a multi-cue shot runs {(end - first) / FPS:.1f}s (> {MAX_SHOT_SECONDS:.0f}s); split it")
        beats = []
        for beat in scene.get("beats", []):
            cue, word = beat.get("cue"), beat.get("word")
            if not isinstance(cue, int) or not scene["first_cue"] <= cue <= last_cue:
                errors.append(f"scene {number}: beat cue {cue} is outside the scene's cues {scene['first_cue']}–{last_cue}")
                continue
            group = words[cue - 1]
            if word is not None and not 1 <= word <= len(group):
                errors.append(f"scene {number}: cue {cue} has {len(group)} timed words; word {word} does not exist")
                continue
            at = group[word - 1]["start"] if word else phrases[cue - 1]["start"]
            spoken = group[word - 1]["text"] if word else (group[0]["text"] if group else phrases[cue - 1]["text"].split()[0])
            if beats and at <= beats[-1]["at_seconds"]:
                errors.append(f"scene {number}: beats must strictly increase in time (cue {cue} word {word})")
            beats.append({"cue": cue, "word": word, "spoken_word": spoken, "at_seconds": round(at, 3),
                          "shot_frame": max(0, ceil(at * FPS) - first), "action": beat.get("action", "")})
        if not beats or beats[0]["cue"] != scene["first_cue"] or (beats[0]["word"] or 1) != 1:
            errors.append(f"scene {number}: the first beat must land on the scene's first cue at its first word")
        beat_times.extend(b["at_seconds"] for b in beats)
        folder = reel / f"scene-{number}"
        folder.mkdir(exist_ok=True)
        timing = {"scene": number, "title": scene.get("title", ""), "renderer": renderer,
                  "width": WIDTH, "height": HEIGHT, "fps": FPS,
                  "first_frame": first, "frame_count": end - first, "first_frame_seconds": round(first / FPS, 3),
                  "duration": f"{(end - first) / FPS - 1e-9:.9f}", "cues": list(range(scene["first_cue"], last_cue + 1)),
                  "cue_text": {c: phrases[c - 1]["text"] for c in range(scene["first_cue"], last_cue + 1)},
                  "beats": beats, "visible_result": scene.get("visible_result", ""),
                  "transition": scene.get("transition", ""), "treatment": scene.get("treatment", "")}
        save(folder / "timing.json", timing)
        print(f"  scene {number:>2} {renderer:<11} frames {first:>4}–{end - 1:<4} ({(end - first) / FPS:4.1f}s) "
              f"cues {scene['first_cue']}–{last_cue}  {len(beats)} beats  {scene.get('title', '')}")
        for beat in beats:
            print(f"        f{beat['shot_frame']:>4} ({beat['at_seconds']:6.2f}s) on '{beat['spoken_word']}': {beat['action'][:90]}")
    beat_times.append(total)
    holds = [(a, b) for a, b in zip(beat_times, beat_times[1:]) if b - a > limit + 1e-6]
    for a, b in holds:
        errors.append(f"no visual beat for {b - a:.1f}s between {a:.2f}s and {b:.2f}s (limit {limit:.1f}s)")
    payoff = 2 * len(phrases) // 3 + 1
    if scenes[-1].get("beats") and scenes[-1]["beats"][-1].get("cue", 0) < payoff:
        errors.append(f"the last scene needs a payoff beat on cue {payoff} or later")
    if errors:
        print("\nPlan problems (fix scene-plan.json, then run timing again):")
        for error in errors:
            print(f"  - {error}")
        raise SystemExit(1)
    print("\nTiming OK: scene-N/timing.json written.")


# ----------------------------------------------------------------------------- sources and rendering
def scene_files(folder: Path) -> dict[str, str]:
    files = {}
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix not in (".html", ".css", ".js", ".svg") or path.name in SUPPLIED:
            continue
        if not SOURCE_NAME.fullmatch(path.name):
            raise Fail(f"{path.name}: use a simple name (letters, digits, - and _) ending in .html/.css/.js/.svg")
        text = path.read_text(encoding="utf-8")
        if len(text.encode()) > MAX_FILE_BYTES:
            raise Fail(f"{path.name} is over {MAX_FILE_BYTES // 1000} KB; split it or simplify the artwork")
        if PLACEHOLDER.search(text):
            raise Fail(f"{path.name} still has starter placeholders: {sorted(set(PLACEHOLDER.findall(text)))}")
        if re.search(r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//""", text) or re.search(r"url\(\s*['\"]?(?:https?:)?//", text):
            raise Fail(f"{path.name} loads a remote asset; the renderer is offline, so inline it or draw it")
        files[path.name] = text
    if "index.html" not in files:
        raise Fail(f"{folder} has no index.html")
    if len(files) > MAX_FILES:
        raise Fail(f"{folder} has more than {MAX_FILES} source files")
    return files


def run_worker(command: list[str], home: Path, output: Path, label: str, stdin=subprocess.DEVNULL) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    with output.open("xb") as video, TemporaryFile() as errors:
        run = subprocess.Popen(command, stdin=stdin, stdout=video, stderr=errors, cwd=home, start_new_session=True,
                               env={"HOME": str(home), "TMPDIR": str(home), "PATH": os.defpath + ":" + os.path.dirname(command[0])})
        try:
            run.wait(timeout=WORKER_TIMEOUT)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
            output.unlink(missing_ok=True)
            raise Fail(f"{label} render timed out after {WORKER_TIMEOUT}s")
        errors.seek(0)
        detail = errors.read().decode(errors="replace").strip()[-2500:]
    if run.returncode or not output.stat().st_size:
        output.unlink(missing_ok=True)
        raise Fail(f"{label} render failed (exit {run.returncode}):\n{detail}")


def render_browser(files: dict[str, str], output: Path, count: int, *, still: int | None = None,
                   master: dict | None = None, clips: dict[int, Path] | None = None) -> None:
    command = renderer_command()
    with TemporaryDirectory(prefix="reelbay-render-") as home, TemporaryFile() as bundle:
        for number, clip in (clips or {}).items():
            shutil.copyfile(clip, Path(home) / f"scene-{number}.mp4")
        bundle.write(json.dumps({"files": files, "master": master}, ensure_ascii=False).encode())
        bundle.seek(0)
        run_worker([*command, str(count), *([] if still is None else [str(still)])], Path(home), output,
                   "Chrome", stdin=bundle)


def render_manim(source: str, output: Path, count: int) -> None:
    reason = manim_ready()
    if reason:
        raise Fail(reason)
    code = (HERE / "manim_worker.py").read_text(encoding="utf-8")
    python = str(Path(sys.executable).resolve())
    # A framework Python (Homebrew, python.org) re-launches itself through Python.app, which the sandbox
    # forbids (no process spawning). Run that inner binary directly; packages come in through argv.
    app = Path(sys.base_prefix) / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    if app.is_file():
        python = str(app.resolve())
    packages = str(Path(sysconfig.get_path("purelib")).resolve())
    with TemporaryDirectory(prefix="reelbay-manim-") as directory:
        home = Path(directory).resolve()
        (home / "shot.py").write_text(source, encoding="utf-8")
        command = [MAC_SANDBOX, "-D", f"PYTHON={python}", "-D", f"PACKAGES={packages}",
                   "-D", f"RUNTIME={Path(sys.base_prefix).resolve()}", "-D", f"WORK={home}",
                   "-p", MANIM_PROFILE, python, "-I", "-S", "-B", "-c", code, packages, str(count)]
        run_worker(command, home, output, "Manim")


def probe_clip(path: Path, count: int) -> None:
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-select_streams", "v",
                            "-show_entries", "stream=width,height,avg_frame_rate,nb_frames", "-of", "json", str(path)],
                           capture_output=True, text=True, check=True, timeout=30)
    stream = json.loads(probe.stdout)["streams"][0]
    got = (stream.get("width"), stream.get("height"), Fraction(stream["avg_frame_rate"]), int(stream.get("nb_frames", 0)))
    if got != (WIDTH, HEIGHT, FPS, count):
        raise Fail(f"expected {count} frames at {WIDTH}x{HEIGHT} {FPS}fps from the renderer, got {got}")


def decode_frames(path: Path, indices: list[int]):
    from PIL import Image
    wanted = sorted(set(indices))
    # ffmpeg's expression parser has a depth limit: decode in chunks.
    out = {}
    for start in range(0, len(wanted), 12):
        chunk = wanted[start:start + 12]
        select = "+".join(f"eq(n\\,{i})" for i in chunk)
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
                              "-vf", f"select={select}", "-fps_mode", "passthrough", "-pix_fmt", "rgb24",
                              "-f", "rawvideo", "-"], capture_output=True, check=True, timeout=WORKER_TIMEOUT).stdout
        size = WIDTH * HEIGHT * 3
        if len(raw) != size * len(chunk):
            raise Fail(f"could not decode frames {chunk} from {path}")
        for n, index in enumerate(chunk):
            out[index] = Image.frombytes("RGB", (WIDTH, HEIGHT), raw[n * size:(n + 1) * size])
    return [out[i] for i in indices]


# ----------------------------------------------------------------------------- captions, sheets, audit
def font(size: int):
    from PIL import ImageFont
    for candidate in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size)


def captioned(image, seconds: float, phrases: list[dict]):
    """Overlay the measured caption the viewer will see at this time (review aid; final captions are a track)."""
    from PIL import Image, ImageDraw
    active = next((p["text"] for p in phrases if p["start"] <= seconds < p["end"]), None)
    if active is None:
        return image
    caption_font, lines = font(36), []
    for word in active.split():
        if lines and caption_font.getlength(f"{lines[-1]} {word}") < WIDTH * .82:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    layer = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(layer)
    for i, line in enumerate(lines):
        y = HEIGHT - 110 - 46 * (len(lines) - i - 1)
        box = draw.textbbox((WIDTH // 2, y), line, font=caption_font, anchor="mm")
        draw.rounded_rectangle((box[0] - 12, box[1] - 5, box[2] + 12, box[3] + 5), radius=6, fill=(0, 0, 0, 210))
        draw.text((WIDTH // 2, y), line, "white", font=caption_font, anchor="mm")
    return Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")


def contact_sheets(images, labels: list[str], folder: Path, prefix: str = "page") -> list[Path]:
    from PIL import Image, ImageDraw
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{prefix}-*.png"):
        old.unlink()
    cols, rows, tw, th, pad, head = 4, 3, 240, 427, 8, 30
    pages = []
    for page, start in enumerate(range(0, len(images), cols * rows), 1):
        chunk = list(zip(images, labels))[start:start + cols * rows]
        sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + head + pad) + pad), (24, 24, 28))
        draw = ImageDraw.Draw(sheet)
        for i, (image, label) in enumerate(chunk):
            x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + head + pad)
            draw.text((x + 2, y + 4), label, (235, 235, 235), font=font(17))
            sheet.paste(image.resize((tw, th)), (x, y + head))
        path = folder / f"{prefix}-{page:02}.png"
        sheet.save(path)
        pages.append(path)
    return pages


def motion_audit(path: Path, count: int, beats: list[float], offset: float = 0.0) -> dict:
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
                          "-vf", "scale=90:160:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True, timeout=WORKER_TIMEOUT).stdout
    luma = np.frombuffer(raw, np.uint8)
    if luma.size != count * 90 * 160:
        raise Fail("the motion audit could not decode every frame")
    changes = np.abs(np.diff(luma.reshape(count, 160, 90).astype(np.int16), axis=0)).mean(axis=(1, 2)).tolist()

    def runs(flags):
        spans, start = [], None
        for index, flag in enumerate([*flags, False]):
            if flag and start is None:
                start = index
            elif not flag and start is not None:
                spans.append((start, index - 1))
                start = None
        return spans

    span = lambda a, b: {"from_seconds": round(offset + a / FPS, 2), "to_seconds": round(offset + (b + 1) / FPS, 2)}
    frozen = [span(a, b) for a, b in runs([c < 0.04 for c in changes]) if (b - a + 1) / FPS >= 0.8]
    events = [i for i, c in enumerate(changes) if c >= 1.5]
    marks = [0, *events, len(changes)]
    gaps = [{"from_seconds": round(offset + a / FPS, 2), "to_seconds": round(offset + b / FPS, 2)}
            for a, b in zip(marks, marks[1:]) if (b - a) / FPS > 3.0]
    half = max(1, FPS // 4)
    energy = [sum(w) / len(w) for w in (changes[max(0, i - half):i + half + 1] for i in range(len(changes)))]
    settled = [span(a, b) for a, b in runs([e < 0.25 for e in energy]) if (b - a + 1) / FPS > 1.5]
    silent = []
    for beat in beats:
        start = max(0, round((beat - offset) * FPS) - 3)
        window = changes[start:start + round(0.8 * FPS)]
        if window and max(window) < 0.5:
            silent.append(round(beat, 2))
    still = sum(c < 0.04 for c in changes)
    return {"moving_percent": round(100 * (1 - still / len(changes)), 1) if changes else 0.0,
            "frozen_stretches": frozen, "gaps_without_a_new_visual_event": gaps,
            "settled_stretches": settled, "beats_without_visible_change": silent,
            "clip_seconds": round(count / FPS, 2)}


def audit_summary(audit: dict) -> str:
    fmt = lambda items: ", ".join(f"{i['from_seconds']:.2f}–{i['to_seconds']:.2f}s" for i in items)
    problems = [text for text, ok in (
        (f"frozen at {fmt(audit['frozen_stretches'])}", audit["frozen_stretches"]),
        (f"no new visual event for over 3s at {fmt(audit['gaps_without_a_new_visual_event'])}", audit["gaps_without_a_new_visual_event"]),
        (f"only micro-motion for over 1.5s at {fmt(audit['settled_stretches'])}", audit["settled_stretches"]),
        ("planned beats with no visible change at " + ", ".join(f"{b:.2f}s" for b in audit["beats_without_visible_change"]),
         audit["beats_without_visible_change"])) if ok]
    head = f"Motion audit: {audit['moving_percent']}% of frames move."
    return head + (" Liveliness problems: " + "; ".join(problems) + "." if problems else " No dead stretches found.")


def sample_frames(count: int, extra: list[int]) -> list[int]:
    indices = set(range(0, count, FPS // 2)) | {count - 1}
    for frame in extra:
        indices.update(f for f in (frame, frame + 6) if 0 <= f < count)
    return sorted(indices)


# ----------------------------------------------------------------------------- commands: shots
def scene_context(folder: Path) -> tuple[dict, dict | None]:
    folder = Path(folder)
    if not (folder / "timing.json").exists():
        # A look proof (look/proof-N/) has no narration clock: a 3-second shot with no captions.
        return {"frame_count": 90, "first_frame": 0, "beats": [], "duration": f"{3 - 1e-9:.9f}"}, None
    timing = load(folder / "timing.json")
    narration = folder.parent / "narration" / "alignment.json"
    return timing, (load(narration) if narration.exists() else None)


def cmd_starter(args) -> None:
    folder = Path(args.scene)
    timing, _ = scene_context(folder)
    if args.action not in STARTERS:
        raise Fail(f"action is one of {', '.join(STARTERS)}")
    count = timing["frame_count"]
    if not 12 <= args.frame <= count - 30:
        raise Fail(f"the action frame needs >= 12 frames of setup and a 1 s hold: pick 12–{count - 30}")
    target = folder / "index.html"
    if target.exists() and not args.force:
        raise Fail(f"{target} exists (use --force to replace it)")
    source = (STYLES / "catalog" / "starters" / f"{STARTERS[args.action]}.html").read_text(encoding="utf-8")
    source = source.replace("__SHOT_DURATION__", timing["duration"]).replace("__ACTION_FRAME__", str(args.frame))
    target.write_text(source, encoding="utf-8")
    left = sorted(set(PLACEHOLDER.findall(source)))
    print(f"{target}: seeded from the {STARTERS[args.action]} starter ({args.action}). Fill these slots with original, "
          f"source-backed art and labels before rendering: {', '.join(left)}")


def is_master(folder: Path) -> bool:
    return Path(folder).name == "master"


def cmd_still(args) -> None:
    from PIL import Image, ImageDraw
    folder = Path(args.folder)
    stills = folder / "stills"
    if is_master(folder):
        reel = folder.parent
        alignment = load(reel / "narration" / "alignment.json")
        files, master, clips = master_bundle(reel, alignment)
        count, offset = frame_count(alignment), 0.0
    else:
        timing, alignment = scene_context(folder)
        count, offset, master, clips = timing["frame_count"], timing["first_frame"] / FPS, None, None
    if not 0 <= args.frame < count:
        raise Fail(f"frame must be 0–{count - 1}")
    png = stills / f"raw-{args.frame:04}.png"
    if (folder / "shot.py").exists():
        clip = stills / "manim-still.mp4"
        render_manim((folder / "shot.py").read_text(encoding="utf-8"), clip, count)
        decode_frames(clip, [args.frame])[0].save(png)
        clip.unlink()
    else:
        files = files if master else scene_files(folder)
        render_browser(files, png, count, still=args.frame, master=master, clips=clips)
    image = Image.open(png).convert("RGB")
    if alignment and not args.no_captions:
        image = captioned(image, offset + args.frame / FPS, alignment["phrases"])
    out = stills / f"still-{args.frame:04}.png"
    if args.compare:
        from PIL import ImageOps
        reference = ImageOps.contain(Image.open(args.compare).convert("RGB"), (WIDTH, HEIGHT))
        board = Image.new("RGB", (WIDTH * 2 + 12, HEIGHT), (40, 40, 44))
        board.paste(reference, ((WIDTH - reference.width) // 2, (HEIGHT - reference.height) // 2))
        board.paste(image, (WIDTH + 12, 0))
        draw = ImageDraw.Draw(board)
        for quarter in (1, 2, 3):
            y = HEIGHT * quarter // 4
            draw.line((WIDTH, y, WIDTH + 12, y), fill=(250, 200, 80), width=3)
        image = board
        out = stills / f"compare-{args.frame:04}.png"
    image.save(out)
    png.unlink()
    print(out)


def cmd_preview(args) -> None:
    folder = Path(args.scene)
    timing, alignment = scene_context(folder)
    count, first = timing["frame_count"], timing["first_frame"]
    video = folder / "preview.mp4"
    if (folder / "shot.py").exists():
        render_manim((folder / "shot.py").read_text(encoding="utf-8"), video, count)
    else:
        render_browser(scene_files(folder), video, count)
    probe_clip(video, count)
    beat_frames = [b["shot_frame"] for b in timing["beats"]]
    indices = sample_frames(count, beat_frames)
    images = decode_frames(video, indices)
    if alignment:
        images = [captioned(img, (first + i) / FPS, alignment["phrases"]) for img, i in zip(images, indices)]
    marks = {b["shot_frame"]: b for b in timing["beats"]}
    labels = [f"#{n} f{i} {i / FPS:.2f}s" + (" BEAT" if i in marks else "") for n, i in enumerate(indices, 1)]
    pages = contact_sheets(images, labels, folder / "sheets")
    audit = motion_audit(video, count, [b["shot_frame"] / FPS for b in timing["beats"]])
    audit["revision"] = sha256(video.read_bytes()).hexdigest()[:12]
    save(folder / "audit.json", audit)
    print(f"{video}  ({count} frames, revision {audit['revision']})")
    print("sheets: " + " ".join(str(p) for p in pages))
    print(audit_summary(audit))


def cmd_motion(args) -> None:
    from PIL import Image, ImageDraw
    video = Path(args.video)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                            "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True, check=True, timeout=120)
    count = int(probe.stdout.strip().split(",")[0])
    indices = [i for i in range(args.frame - 2, args.frame + 4) if 0 <= i < count]
    images = decode_frames(video, indices)
    tw, th = 240, 427
    strip = Image.new("RGB", (len(images) * (tw + 6) + 6, th + 36), (24, 24, 28))
    draw = ImageDraw.Draw(strip)
    for n, (image, index) in enumerate(zip(images, indices)):
        x = 6 + n * (tw + 6)
        draw.text((x + 2, 6), f"f{index} {index / FPS:.2f}s" + (" <" if index == args.frame else ""),
                  (250, 200, 80) if index == args.frame else (235, 235, 235), font=font(17))
        strip.paste(image.resize((tw, th)), (x, 32))
    out = video.parent / "stills" / f"motion-{args.frame:04}.png"
    out.parent.mkdir(exist_ok=True)
    strip.save(out)
    print(out)


# ----------------------------------------------------------------------------- commands: master edit
class SceneSlots(HTMLParser):
    def __init__(self, source: str):
        super().__init__()
        self.slots: list[tuple[int, int]] = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "data-reel-scene" not in values:
            return
        scene, cue = values.get("data-reel-scene") or "", values.get("data-start-cue") or ""
        if tag != "div" or not scene.isdecimal() or not cue.isdecimal():
            raise Fail('use one <div data-reel-scene="N" data-start-cue="C"></div> per scene')
        self.slots.append((int(scene), int(cue)))


def scaffold(plan: dict, alignment: dict) -> str:
    cues = [0, *(scene["first_cue"] for scene in plan["scenes"][1:])]
    slots = "\n".join(f'<div data-reel-scene="{i}" data-start-cue="{cue}"></div>' for i, cue in enumerate(cues, 1))
    return f"""<!doctype html>
<style>
body {{ margin: 0; }}
main {{ position: relative; width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; }}
[data-reel-scene] {{ position: absolute; inset: 0; }}
</style>
<main data-composition-id="reel" data-start="0" data-duration="{frame_count(alignment) / FPS}"
      data-width="{WIDTH}" data-height="{HEIGHT}">
{slots}
</main>
<script src="gsap.min.js"></script>
<script>window.__timelines = {{reel: gsap.timeline({{paused: true}})}};</script>
"""


def master_bundle(reel: Path, alignment: dict) -> tuple[dict, dict, dict]:
    plan = load(reel / "scene-plan.json")
    master_dir = reel / "master"
    if not (master_dir / "index.html").exists():
        raise Fail(f"{master_dir / 'index.html'} is missing; run `reelkit.py master {reel} --scaffold` first")
    files = scene_files(master_dir)
    slots = SceneSlots(files["index.html"]).slots
    spans = scene_spans(plan, alignment)
    if [s for s, _ in slots] != list(range(1, len(spans) + 1)):
        raise Fail("keep exactly one scene slot per planned scene, in order")
    count, scenes, clips, previous = frame_count(alignment), [], {}, -1
    for (number, cue), (first, end) in zip(slots, spans):
        if (number == 1 and cue != 0) or (number > 1 and not 1 <= cue <= len(alignment["phrases"])):
            raise Fail("use cue 0 for the opening and measured phrase cue numbers for later cuts")
        cut = cue_frame(alignment, cue)
        if cut >= count or cut <= previous:
            raise Fail("every cut must land on a distinct, increasing frame inside the take")
        previous = cut
        folder = reel / f"scene-{number}"
        clip = (folder / "shot.py").exists()
        if clip:
            if not (folder / "preview.mp4").exists():
                raise Fail(f"scene {number} is Manim but has no preview.mp4; run preview first")
            clips[number] = folder / "preview.mp4"
        else:
            for name, text in scene_files(folder).items():
                files[f"scene-{number}/{name}"] = text
        scenes.append({"number": number, "cue": cue, "cut": cut, "first": first, "frames": end - first, "clip": clip})
    master = {"scenes": scenes, "cue_frames": [0, *(cue_frame(alignment, c) for c in range(1, len(alignment["phrases"]) + 1))]}
    return files, master, clips


def cmd_master(args) -> None:
    reel = Path(args.reel)
    alignment = load(reel / "narration" / "alignment.json")
    plan = load(reel / "scene-plan.json")
    master_dir = reel / "master"
    if args.scaffold:
        master_dir.mkdir(exist_ok=True)
        target = master_dir / "index.html"
        if target.exists() and not args.force:
            raise Fail(f"{target} exists (use --force to replace it)")
        target.write_text(scaffold(plan, alignment), encoding="utf-8")
        print(target)
        return
    files, master, clips = master_bundle(reel, alignment)
    count = frame_count(alignment)
    video = master_dir / "preview.mp4"
    render_browser(files, video, count, master=master, clips=clips)
    probe_clip(video, count)
    cuts = [scene["cut"] for scene in master["scenes"]]
    indices = sample_frames(count, []) + [f for c in cuts for f in (c - 1, c) if 0 <= f < count]
    indices = sorted(set(indices))
    images = [captioned(img, i / FPS, alignment["phrases"]) for img, i in zip(decode_frames(video, indices), indices)]
    labels = [f"#{n} f{i} {i / FPS:.2f}s" + (" CUT" if i in cuts else "") for n, i in enumerate(indices, 1)]
    pages = contact_sheets(images, labels, master_dir / "sheets")
    beats = [b["at_seconds"] for n in range(1, len(cuts) + 1)
             for b in load(reel / f"scene-{n}" / "timing.json", {"beats": []})["beats"]]
    audit = motion_audit(video, count, beats)
    save(master_dir / "audit.json", audit)
    narration = reel / "narration"
    final = reel / "final.mp4"
    final.unlink(missing_ok=True)
    mux = subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(video),
        "-i", str(narration / "narration.wav"), "-i", str(narration / "captions.vtt"),
        "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0", "-metadata:s:s:0", "language=eng",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-c:s", "mov_text", "-t", f"{count / FPS:.9f}", "-movflags", "+faststart", str(final),
    ], capture_output=True, text=True, timeout=WORKER_TIMEOUT)
    if mux.returncode:
        raise Fail(f"ffmpeg could not mux the final reel: {mux.stderr.strip()[-1500:]}")
    from verify_media import Alignment, verify_output
    checked = verify_output(final, Alignment.model_validate(alignment), narration / "narration.wav", require_captions=True)
    save(reel / "verify.json", checked.model_dump())
    print(f"{video}\nsheets: " + " ".join(str(p) for p in pages))
    print(audit_summary(audit))
    print(f"cuts at frames {cuts}")
    print(f"{final}: verified {checked.width}x{checked.height} {checked.fps}fps {checked.video_codec}/{checked.audio_codec}, "
          f"{checked.video_seconds:.2f}s video vs {checked.narration_seconds:.2f}s narration, {checked.phrase_cues} caption cues")


# ----------------------------------------------------------------------------- PDF text fallback
def cmd_pdftext(args) -> None:
    """Plain text per page, for PDFs without bookmarks or numbered headings (pdf_topics.py refuses those)."""
    import pypdfium2 as pdfium
    document = pdfium.PdfDocument(str(args.pdf))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    pages = []
    for index in range(len(document)):
        text = document[index].get_textpage().get_text_bounded()
        pages.append({"page_index": index, "text": " ".join(text.split())})
    save(out, {"source": str(Path(args.pdf).resolve()), "pages": pages})
    empty = sum(not page["text"] for page in pages)
    print(f"{out}: {len(pages)} pages" + (f", {empty} without text (a scan needs OCR first)" if empty else ""))


# ----------------------------------------------------------------------------- self test
def cmd_selftest(_args) -> None:
    """Render a real still in headless Chrome and a real clip in the Manim sandbox."""
    from PIL import Image
    failures = 0
    with TemporaryDirectory(prefix="reelbay-selftest-") as tmp:
        shot = ('<!doctype html><style>body{margin:0;background:#191512}</style>'
                '<main data-composition-id="shot" data-start="0" data-duration="0.1" data-width="720" data-height="1280">'
                '<svg width="720" height="1280"><circle id="c" cx="360" cy="640" r="120" fill="#F2A18A"/></svg></main>'
                '<script src="gsap.min.js"></script><script src="reel-motion.js"></script><script>'
                'const shot=gsap.timeline({paused:true});shot.to("#c",{attr:{r:200},duration:.1},0);'
                'window.__timelines={shot};</script>')
        try:
            png = Path(tmp) / "still.png"
            render_browser({"index.html": shot}, png, 3, still=2)
            pixel = Image.open(png).convert("RGB").getpixel((360, 640))
            print(f"  ok  Chrome/GSAP still rendered ({WIDTH}x{HEIGHT}, centre pixel {pixel})")
        except SystemExit as error:
            failures += 1
            print(f"  --  Chrome/GSAP still failed: {error}")
        reason = manim_ready()
        if reason:
            print(f"  --  Manim skipped: {reason} (optional)")
        else:
            try:
                clip = Path(tmp) / "manim.mp4"
                render_manim("from manim import Circle, Scene\nclass Shot(Scene):\n    def construct(self):\n"
                             "        self.add(Circle())\n        self.wait(SHOT_SECONDS)\n", clip, 3)
                probe_clip(clip, 3)
                print("  ok  Manim clip rendered inside the macOS sandbox")
            except SystemExit as error:
                failures += 1
                print(f"  --  Manim clip failed: {error}")
    raise SystemExit(1 if failures else 0)


# ----------------------------------------------------------------------------- entry point
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor").set_defaults(run=cmd_doctor)
    sub.add_parser("selftest").set_defaults(run=cmd_selftest)
    for name, run in (("init", cmd_init), ("status", cmd_status)):
        p = sub.add_parser(name); p.add_argument("project"); p.set_defaults(run=run)
    p = sub.add_parser("approve"); p.add_argument("project"); p.add_argument("gate"); p.set_defaults(run=cmd_approve)
    p = sub.add_parser("promote"); p.add_argument("project"); p.set_defaults(run=cmd_promote)
    p = sub.add_parser("reopen"); p.add_argument("project"); p.add_argument("id"); p.set_defaults(run=cmd_reopen)
    p = sub.add_parser("batch"); p.add_argument("project"); p.add_argument("n", nargs="?", type=int)
    p.set_defaults(run=cmd_batch)
    p = sub.add_parser("layout"); p.add_argument("project"); p.add_argument("n", type=int); p.set_defaults(run=cmd_layout)
    p = sub.add_parser("scriptcheck"); p.add_argument("project"); p.set_defaults(run=cmd_scriptcheck)
    p = sub.add_parser("chapter"); p.add_argument("project"); p.add_argument("id", nargs="?")
    p.add_argument("--force", action="store_true"); p.set_defaults(run=cmd_chapter)
    p = sub.add_parser("styles"); p.add_argument("--json", action="store_true"); p.set_defaults(run=cmd_styles)
    p = sub.add_parser("look"); p.add_argument("project"); p.add_argument("id", nargs="?")
    p.add_argument("--custom"); p.add_argument("--ref", action="append", default=[]); p.set_defaults(run=cmd_look)
    p = sub.add_parser("pdftext"); p.add_argument("pdf"); p.add_argument("output"); p.set_defaults(run=cmd_pdftext)
    p = sub.add_parser("timing"); p.add_argument("reel"); p.set_defaults(run=cmd_timing)
    p = sub.add_parser("starter"); p.add_argument("scene"); p.add_argument("action")
    p.add_argument("--frame", type=int, required=True); p.add_argument("--force", action="store_true"); p.set_defaults(run=cmd_starter)
    p = sub.add_parser("still"); p.add_argument("folder"); p.add_argument("--frame", type=int, required=True)
    p.add_argument("--compare"); p.add_argument("--no-captions", action="store_true"); p.set_defaults(run=cmd_still)
    p = sub.add_parser("preview"); p.add_argument("scene"); p.set_defaults(run=cmd_preview)
    p = sub.add_parser("motion"); p.add_argument("video"); p.add_argument("--frame", type=int, required=True); p.set_defaults(run=cmd_motion)
    p = sub.add_parser("master"); p.add_argument("reel"); p.add_argument("--scaffold", action="store_true")
    p.add_argument("--force", action="store_true"); p.set_defaults(run=cmd_master)
    args = parser.parse_args()
    if args.command == "look" and not (args.id or args.custom):
        parser.error("give a look id or --custom")
    args.run(args)


if __name__ == "__main__":
    main()
