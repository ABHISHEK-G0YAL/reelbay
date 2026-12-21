---
name: reel-scenes
description: Step 05 of reelbay. Directs a narrated reel - splits it into shots on measured phrase cues, gives every shot a chain of cause-and-effect visual beats landing on spoken words, a visible result and a motivated transition - then checks the plan against the real narration timing (no stretch over ~3 s without a new visual event). Use after a reel's narration exists, or when shots must be re-planned.
argument-hint: "[project-dir] [reel-id]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 05 · Scene plan (direct the reel on the measured voice)

Inputs: `reels/<id>/script.json` (objective, sources, the three visual ideas), `narration/alignment.json`
(cue and word times), `style.json`. Read `craft-editorial`, `craft-liveliness` and the look's craft
skills. The visual ideas from the script are suggestions, not facts.

Print the cues with their words and times to plan against:
```bash
python3 - <<'PY'
import json; a = json.load(open("<project>/reels/<id>/narration/alignment.json"))
words = a["words"]
for n, p in enumerate(a["phrases"], 1):
    ws = [w for w in words if p["start"] - 1e-3 <= w["start"] < p["end"] + 1e-3]
    print(f"cue {n:>2} {p['start']:6.2f}-{p['end']:6.2f}  " + " ".join(f"{i}:{w['text']}" for i, w in enumerate(ws, 1)))
PY
```

Write `reels/<id>/scene-plan.json` (format in `<reelbay>/reference/formats.md`):
- **A visual thread** from hook to payoff; recurring objects and characters stay consistent and carry actions
  across shots.
- **Pacing is enforced**: a new visible event every 1.5–3 s; a 30 s reel usually needs 6–10 shots and
  12–20 beats. Never a slideshow: a still picture with changing captions is not a beat.
- **A beat** is one concrete visible event: a subject acts or completes an action, something reacts
  (recoils, bends, flows, lights up), a new element enters with motion, a stroke or arrow draws, a counter
  changes, or the camera reframes inside the shot (push to a detail, pull back to context, pan along a
  chain). Active verbs: what moves, from where to where, what it causes. Zooms and text changes are extra
  beats between actions, never instead of them. Each shot: a chain of two to five cause-and-effect beats,
  each on the word that names it (`cue` + 1-based `word`).
- **Scenes** start at concept or story transitions, or where a new place, scale or viewpoint refreshes the
  eye; first scene at cue 1; up to 12; a shot that spans several cues lasts at most 8 s.
- **treatment** per scene: `cutout` (layered illustrated subjects: reveal, entrance, physical action),
  `diagram` (fixed layout; relationships, comparisons, markers), `vector-deformation` (bend or reshape a
  vector part in place), `coordinate-trace` (a source-backed curve with an attached marker).
  **renderer**: `hyperframes` by default; `manim` for coordinate traces and the Manim Visual Proof look
  when `reelkit doctor` shows Manim (macOS only).
- **visible_result**: what the last frame proves, with the important source conditions still visible.
- **transition**: why the cut lands on this cue and what the eye follows from the previous shot's last frame
  (match cuts, whip moves, reframing; no dissolves). For a comparison, hold setup and viewpoint constant.
- Make invisible mechanisms visible with diagrammatic marks (charges, field lines, flow arrows, glow) that
  follow the source; never invent literal effects the source contradicts. Cite topics per scene.
- Plain-text descriptions only: no code, paths or URLs in the plan.

Check it against the real timing, and repeat until it passes:
```bash
reelkit timing <project>/reels/<id>
```
It prints every scene's frame range and every beat's shot frame, and writes `scene-N/timing.json`. Show the
user the scene list in a few lines (title, seconds, beats), then go to `reel-shots`. No gate here; the user
will judge the result at gate 3.
