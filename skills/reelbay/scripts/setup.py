#!/usr/bin/env python3
"""reelbay machine setup: check what is installed, install what is missing (standard library only).

  setup.py check [--json]        what each part of reelbay needs, what is there, what is missing
  setup.py install <part>...     install parts: core voice renderer manim (or: all-missing)
  setup.py reuse <path>          use an existing Python env (a venv folder or its python) and/or node_modules
  setup.py selftest              render a test still (Chrome) and a test clip (Manim) for real
  setup.py done | decline        record that setup finished, or that the user said not now
  setup.py hook                  (Claude Code SessionStart hook) remind the agent once until setup is answered

Everything goes under ~/.reelbay (or $REELBAY_HOME): venv/, renderer/node_modules, config.json, setup.json.
Nothing here uses sudo. Homebrew is only used, with the user's yes, for ffmpeg or node.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PACK = SCRIPTS.parent
HOME = Path(os.environ.get("REELBAY_HOME", Path.home() / ".reelbay")).expanduser()
CONFIG, MARKER, VENV = HOME / "config.json", HOME / "setup.json", HOME / "venv"
CORE_MODULES = ["pypdf", "pypdfium2", "pydantic", "PIL", "numpy"]
VOICE_MODULES = ["mlx_audio", "huggingface_hub"]
APPLE_SILICON = sys.platform == "darwin" and platform.machine() == "arm64"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def read(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def env_python() -> str | None:
    python = read(CONFIG, {}).get("python")
    if python and Path(python).exists():
        return python
    candidate = VENV / "bin" / "python"
    return str(candidate) if candidate.exists() else None


def modules_in(python: str | None, modules: list[str]) -> dict[str, bool]:
    if not python:
        return {m: False for m in modules}
    code = ("import json,importlib.util as u;"
            f"print(json.dumps({{m: u.find_spec(m) is not None for m in {modules!r}}}))")
    try:
        out = subprocess.run([python, "-c", code], capture_output=True, text=True, timeout=60)
        return json.loads(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {m: False for m in modules}


def node_modules() -> Path | None:
    for candidate in (os.environ.get("REELBAY_NODE_MODULES"), read(CONFIG, {}).get("node_modules"),
                      str(HOME / "renderer" / "node_modules"), str(PACK / "renderer" / "node_modules")):
        if candidate and has_renderer_modules(Path(candidate).expanduser()):
            return Path(candidate).expanduser()
    return None


def has_renderer_modules(nm: Path) -> bool:
    gsap = (nm / "gsap" / "dist" / "gsap.min.js").is_file() or any(nm.glob("hyperframes/dist/vendor/npm/gsap@*/dist/gsap.min.js"))
    return gsap and (nm / "playwright-core" / "index.mjs").is_file()


def node_version() -> tuple[int, ...] | None:
    node = shutil.which("node")
    if not node:
        return None
    try:
        return tuple(int(x) for x in subprocess.run([node, "--version"], capture_output=True, text=True,
                                                     timeout=20).stdout.strip().lstrip("v").split("."))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def chrome() -> str | None:
    for configured in (os.environ.get("REELBAY_CHROME"), os.environ.get("HYPERFRAMES_BROWSER_PATH")):
        if configured and os.access(configured, os.X_OK):
            return configured
    if os.access(MAC_CHROME, os.X_OK):
        return MAC_CHROME
    return next((shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
                 if shutil.which(n)), None)


def voice_models_cached() -> bool:
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    return all((hub / f"models--mlx-community--{name}").is_dir() for name in
               ("Qwen3-TTS-12Hz-1.7B-VoiceDesign-4bit", "Qwen3-ForcedAligner-0.6B-8bit"))


def reuse_candidates() -> list[dict]:
    """Existing venvs / node_modules in the usual project folders that already have what reelbay needs."""
    roots = [Path.cwd(), *(Path.home() / d for d in ("workspace", "Workspace", "code", "projects", "src", "dev"))]
    found, seen = [], set()
    key = lambda path: (path.stat().st_dev, path.stat().st_ino)  # one folder may appear under two spellings
    try:
        seen.add(key(VENV))
    except OSError:
        pass
    for root in roots:
        if not root.is_dir():
            continue
        for project in [root, *sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))][:200]:
            for venv in (project / ".venv", project / "venv"):
                python = venv / "bin" / "python"
                if python.exists() and key(venv) not in seen:
                    seen.add(key(venv))
                    have = modules_in(str(python), CORE_MODULES + VOICE_MODULES + ["manim"])
                    if all(have[m] for m in CORE_MODULES):
                        found.append({"kind": "python", "path": str(python),
                                      "voice": all(have[m] for m in VOICE_MODULES), "manim": have["manim"]})
            nm = project / "node_modules"
            if nm.is_dir() and key(nm) not in seen and has_renderer_modules(nm):
                seen.add(key(nm))
                found.append({"kind": "node_modules", "path": str(nm)})
    return found


def check() -> dict:
    python = env_python()
    core_mods = modules_in(python, CORE_MODULES)
    voice_mods = modules_in(python, VOICE_MODULES)
    manim_mod = modules_in(python, ["manim"])["manim"]
    node = node_version()
    parts = {
        "core": {
            "what": "PDF topics, stills, contact sheets, motion audit, final check",
            "needs": {"python 3.10+": sys.version_info >= (3, 10), "ffmpeg + ffprobe": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
                      **{f"python: {m}": ok for m, ok in core_mods.items()}},
            "install": "a private Python env in ~/.reelbay/venv with pypdf, pypdfium2, pydantic, Pillow, numpy (~60 MB)"
                       + ("; ffmpeg from Homebrew" if not shutil.which("ffmpeg") else ""),
        },
        "voice": {
            "what": "Qwen3 narration and word alignment",
            "needs": {"Apple silicon Mac": APPLE_SILICON, **{f"python: {m}": ok for m, ok in voice_mods.items()},
                      "voice + aligner models downloaded": voice_models_cached()},
            "install": "mlx-audio into the env (~400 MB) and the two Qwen models from Hugging Face (~2.3 GB, one time)",
        },
        "renderer": {
            "what": "HyperFrames/GSAP shots and the master edit in headless Chrome",
            "needs": {"node 22+": bool(node and node[0] >= 22), "Chrome or Chromium": bool(chrome()),
                      "gsap + playwright-core": bool(node_modules())},
            "install": "gsap and playwright-core into ~/.reelbay/renderer (~10 MB)"
                       + ("; node from Homebrew" if not node or node[0] < 22 else "")
                       + ("; Google Chrome must be installed by you (or set REELBAY_CHROME)" if not chrome() else ""),
        },
        "manim": {
            "what": "optional Manim shots (macOS, sandboxed)",
            "needs": {"macOS sandbox-exec": sys.platform == "darwin" and os.access("/usr/bin/sandbox-exec", os.X_OK),
                      "python: manim": manim_mod},
            "install": "Manim Community into the env (~150 MB; may need `brew install cairo pango pkg-config`)",
            "optional": True,
        },
    }
    for part in parts.values():
        part["ready"] = all(part["needs"].values())
        part.setdefault("optional", False)
    if not APPLE_SILICON:
        parts["voice"]["install"] = "not possible here: the Qwen voice runs only on Apple silicon"
    return {"home": str(HOME), "python": python, "node_modules": str(node_modules() or ""),
            "parts": parts, "missing": [k for k, v in parts.items() if not v["ready"]],
            "setup": read(MARKER, {}), "reuse": [] if all(p["ready"] for p in parts.values()) else reuse_candidates()}


def show(report: dict) -> None:
    print(f"reelbay setup ({report['home']})")
    print(f"  python env:   {report['python'] or '-'}")
    print(f"  node_modules: {report['node_modules'] or '-'}")
    for name, part in report["parts"].items():
        state = "ready" if part["ready"] else ("missing (optional)" if part["optional"] else "missing")
        print(f"\n  [{state}] {name}: {part['what']}")
        for need, ok in part["needs"].items():
            print(f"      {'ok' if ok else '--'}  {need}")
        if not part["ready"]:
            print(f"      to install: {part['install']}")
    if report["reuse"]:
        print("\n  Already on this computer and usable as is:")
        for item in report["reuse"]:
            extra = "" if item["kind"] != "python" else f" (voice: {'yes' if item['voice'] else 'no'}, manim: {'yes' if item['manim'] else 'no'})"
            print(f"      {item['kind']}: {item['path']}{extra}   -> setup.py reuse {item['path']}")
    print("\n  missing: " + (", ".join(report["missing"]) or "nothing"))


def run(command: list[str], **kwargs) -> None:
    print("$ " + " ".join(command), flush=True)
    subprocess.run(command, check=True, **kwargs)


def ensure_venv() -> str:
    python = env_python()
    if python:
        return python
    run([sys.executable, "-m", "venv", str(VENV)])
    run([str(VENV / "bin" / "python"), "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
    return str(VENV / "bin" / "python")


def brew(formula: str) -> None:
    if not shutil.which("brew"):
        raise SystemExit(f"{formula} is missing and Homebrew is not installed: install {formula} yourself, then run check again.")
    run(["brew", "install", formula])


def install(parts: list[str]) -> None:
    if parts == ["all-missing"]:
        parts = check()["missing"]
    for part in parts:
        print(f"\n== {part}", flush=True)
        if part == "core":
            if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
                brew("ffmpeg")
            run([ensure_venv(), "-m", "pip", "install", "--quiet", "-r", str(PACK / "requirements.txt")])
        elif part == "voice":
            if not APPLE_SILICON:
                print("skipped: the Qwen voice needs an Apple silicon Mac")
                continue
            python = ensure_venv()
            run([python, "-m", "pip", "install", "--quiet", "-r", str(PACK / "requirements-audio.txt")])
            print("downloading the Qwen voice and aligner models (about 2.3 GB, one time)…", flush=True)
            run([python, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import narrate as n; "
                 "n.model_snapshot(n.VOICE_MODEL, n.VOICE_REVISION); n.model_snapshot(n.ALIGNER_MODEL, n.ALIGNER_REVISION)",
                 str(SCRIPTS)], env={**os.environ, "REELBAY_NO_REEXEC": "1"})
        elif part == "renderer":
            node = node_version()
            if not node or node[0] < 22:
                brew("node")
            target = HOME / "renderer"
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PACK / "renderer" / "package.json", target / "package.json")
            run(["npm", "install", "--no-fund", "--no-audit", "--loglevel=error"], cwd=target)
            config = read(CONFIG, {})
            config["node_modules"] = str(target / "node_modules")
            write(CONFIG, config)
            if not chrome():
                print("note: no Chrome/Chromium found. Install Google Chrome, or set REELBAY_CHROME to a Chromium binary.")
        elif part == "manim":
            python = ensure_venv()
            try:
                run([python, "-m", "pip", "install", "--quiet", "-r", str(PACK / "requirements-manim.txt")])
            except subprocess.CalledProcessError:
                raise SystemExit("Manim did not install. On macOS run `brew install cairo pango pkg-config`, then install manim again.")
        else:
            raise SystemExit(f"unknown part {part!r}: core, voice, renderer, manim or all-missing")
    print("\nInstalled. Run `setup.py check` to confirm, then `setup.py selftest`.")


def reuse(paths: list[str]) -> None:
    config = read(CONFIG, {})
    for raw in paths:
        path = Path(raw).expanduser()
        if path.name == "node_modules" or (path / "playwright-core").exists():
            if not has_renderer_modules(path):
                raise SystemExit(f"{path} has no gsap (or hyperframes) and playwright-core")
            config["node_modules"] = str(path.resolve())
        else:
            python = path / "bin" / "python" if path.is_dir() else path
            if not python.exists():
                raise SystemExit(f"no Python at {python}")
            config["python"] = str(python)
        write(CONFIG, config)
        print(f"reelbay will use {path}")


def selftest() -> None:
    python = env_python() or sys.executable
    result = subprocess.run([python, str(SCRIPTS / "reelkit.py"), "selftest"], text=True)
    raise SystemExit(result.returncode)


def mark(status: str) -> None:
    report = check()
    write(MARKER, {"status": status, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                   "ready": {k: v["ready"] for k, v in report["parts"].items()}})
    print(f"reelbay setup recorded as {status} in {MARKER}")


def hook() -> None:
    """SessionStart: stay silent once setup was done or declined; otherwise ask the agent to offer it once."""
    if MARKER.exists():
        return
    setup = f'python3 "{SCRIPTS / "setup.py"}"'
    context = (
        "The reelbay plugin (PDF book -> narrated explainer reels) is installed but has not been set up on this "
        "computer yet. In your first reply of this session, alongside whatever the user asked, ask them one yes/no "
        "question (use AskUserQuestion if you have it): \"reelbay is installed but not set up. Check this computer "
        "and install what it needs now?\" If yes: follow the reelbay-setup skill (/reelbay:reelbay-setup). "
        f"If no: run `{setup} decline` so you do not ask again, and tell them /reelbay:reelbay-setup sets it up later. "
        "Ask only once. If another plugin asks the same kind of question this session, ask both in one AskUserQuestion call.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}))


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    command, rest = args[0], args[1:]
    if command == "check":
        report = check()
        print(json.dumps(report, indent=1)) if "--json" in rest else show(report)
    elif command == "install":
        install(rest or ["all-missing"])
    elif command == "reuse":
        reuse(rest)
    elif command == "selftest":
        selftest()
    elif command in ("done", "decline"):
        mark("done" if command == "done" else "declined")
    elif command == "hook":
        hook()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
