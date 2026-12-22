# Reelbay tools

`reelkit` = `python3 <reelbay>/scripts/reelkit.py` (`<reelbay>` = the master skill's folder).

| Command | What it does |
|---|---|
| `reelkit doctor` | Lists what is installed for each step, and the install commands (ask the user before installing). |
| `reelkit init <project>` | Creates `look/`, `reels/`, `state.json`. |
| `python3 <reelbay>/scripts/pdf_topics.py <book.pdf> <project>/book` | Topic tree with passages (`topics.json`), `original.pdf`, `interactive.pdf` (links per topic). Needs bookmarks or numbered headings. |
| `reelkit pdftext <book.pdf> <project>/book-pages.json` | Plain page text when the PDF has no structure. Scans need OCR first. |
| `reelkit status <project>` / `reelkit approve <project> <gate>` | Where things stand (scripts approved, changes asked, waiting); record a user decision: `script:<id>`, `changes:<id>`, `plan` (every script still waiting), `look`, `reel:<id>`. |
| `reelkit promote <project>` / `reelkit reopen <project> <id>` | Copy newly approved scripts to `reels/<id>/script.json`; after revising a script the user sent back, set it waiting for them again. |
| `reelkit chapter <project> [<id>\|next] [--force]` | List chapters and progress; start the next chapter (refuses while the current one has unapproved reels). |
| `reelkit batch <project> [<n>]` | The current chapter's planning batches (document-reels grouping); writes batch n's numbered blocks. |
| `reelkit layout <project> <n>` | Times the working narrations, checks `layout.json` with the service's merge/split rules, sets each reel's target and adds the batch's reels to `plan.json`. |
| `reelkit scriptcheck <project>` | The service's draft checks on every unapproved script (≤30 phrases, ≤165 characters, length in target, no page talk). |
| `book_tree.py read <pdf> <book-dir>` / `drop <book-dir> <n>…` | The chapter tree, bookmarks first, as document-reels reads it; drop front matter marked `may_discard`. |
| `reelkit styles [--json]` / `reelkit look <project> <id>` (or `--custom TEXT --ref IMG`) | The 55 looks; lock one in `style.json`. |
| `python3 <reelbay>/scripts/narrate.py reels/<id>/script.json reels/<id>/narration [--tempo 1.0–1.4]` | One continuous British English Qwen3 take, whole-take tempo (default 1.2×), Qwen3 forced alignment → `narration.wav`, `captions.vtt`, `alignment.json` with phrase and word timings. Output folder must be new. Apple silicon. |
| `reelkit timing reels/<id>` | Checks `scene-plan.json` against the measured narration; writes `scene-N/timing.json`. |
| `reelkit starter reels/<id>/scene-N <action> --frame F` | Seeds `index.html` from an editable starter: `artifact-reveal`, `matched-comparison`, `process-trace`, `cause-effect`. F = the action's shot frame. Fill every `__SLOT__`. |
| `reelkit still <scene-dir> --frame F [--compare REF.png] [--no-captions]` | Renders one frame with the measured caption drawn on (review aid). `--compare` puts a style reference on the left. → `stills/still-FFFF.png` or `stills/compare-FFFF.png`. Works on `master/` too. |
| `reelkit preview <scene-dir>` | Renders the shot (HyperFrames in headless Chrome, or Manim in the macOS sandbox), checks frame count and size, writes `preview.mp4`, numbered contact sheets `sheets/page-NN.png` (every 0.5 s, beat frames and beat+6, captions drawn on) and `audit.json` (motion audit). |
| `reelkit motion <video> --frame F` | Six consecutive frames F-2…F+3 in one strip → `stills/motion-FFFF.png`. |
| `reelkit master reels/<id> --scaffold` | Writes `master/index.html` with one slot per scene. |
| `reelkit master reels/<id>` | Renders the master edit, writes sheets (every 0.5 s and both sides of each cut) and the audit, muxes narration + caption track into `final.mp4`, and verifies it (720x1280, 30 fps, H.264/AAC, durations match, audible, captions present) → `verify.json`. |
| `python3 <reelbay>/scripts/verify_media.py reels/<id>/narration --video reels/<id>/final.mp4` | The delivery check on its own. |
| `python3 <reelbay>/desk/server.py <project> [--port 4880]` | The studio page: style grid, PDF, chapters and reel cards with every stage, and the user's decisions. |

## The motion audit
`audit.json`: `moving_percent`; `frozen_stretches` (no pixel change ≥0.8 s); `gaps_without_a_new_visual_event`
(>3 s); `settled_stretches` (only micro-motion >1.5 s); `beats_without_visible_change` (a planned beat
with nothing changing in the 0.8 s around it). Fix every item before asking for a motion review, unless the
stretch is a deliberate held proof that still breathes.

## Shot sandbox rules (the renderer enforces them)
- 720x1280 root `<main data-composition-id="shot" data-width="720" data-height="1280" data-duration="…">`
  and `window.__timelines = {shot}` holding one **paused** GSAP timeline. The renderer seeks it frame by
  frame with callbacks suppressed: tween visible properties, or drive drawing with `ReelMotion.drive`.
- `gsap.min.js` and `reel-motion.js` are supplied: load them with `<script src="gsap.min.js">` and
  `<script src="reel-motion.js">`. The supplied GSAP defaults to `power1.inOut`.
- Up to 16 HTML/CSS/JS/SVG files, ≤96 KB each, simple names. No network, no remote fonts or images, no
  `Math.random()` without a fixed seed, no media `.play()`.
- Manim: `shot.py` defines `class Shot(Scene)`; Cairo renderer, `Text` (no `Tex`/`MathTex`), no files or
  programs, frame 4.5 × 8 units; `SHOT_SECONDS` is injected; finish on a readable hold.
- Master: root `data-composition-id="reel"`, `window.__timelines.reel` paused, one
  `<div data-reel-scene="N" data-start-cue="C"></div>` per scene in order (cue 0 for the opening),
  `reelCue(C)` gives a cue's time. Scene folders are mounted as `scene-N/`; Manim scenes as their approved
  `preview.mp4`.

## Names in the craft skills → reelbay
The craft skills come from the Reels service, where the agent had built-in tools. Here:

| Craft skill says | In reelbay |
|---|---|
| `inspect_still(frame)` | `reelkit still <scene> --frame F --compare <style reference>`, then read the PNG |
| `render_preview` | `reelkit preview <scene>`; read `audit.json` and every `sheets/page-NN.png` |
| `inspect_preview(page)`, "numbered sheets" | `sheets/page-NN.png` (samples are numbered `#n`, with frame and time) |
| `inspect_motion(frame)` | `reelkit motion <scene>/preview.mp4 --frame F` |
| `review_still`, "independent review", "art check" | the fresh reviewer (`reel-reviewer`), still mode |
| `render_preview(approve_frame=…)` | record the approved still frame in `scene-N/review.json` |
| `read_timeline` | `scene-N/timing.json` (from `reelkit timing`), `master/index.html` slots |
| `list_assets`, `use_asset`, `offer_asset` | `reels/<id>/assets/*.svg`: save reusable originals there; copy one into a scene folder to use it |
| `start_motion_template`, `motion_starters`, `eligible_cues` | `reelkit starter <scene> <action> --frame F` |
| `plan_choreography` | write `scene-N/choreography.json` |
| `visual_tools`, "tool catalog" | HyperFrames/GSAP SVG in Chrome; Manim Community on macOS; nothing else |
| "the service", "the picker" | the desk and `style.json` |
