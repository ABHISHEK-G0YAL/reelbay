---
name: reel-shots
description: Step 06 of reelbay. Authors every shot of a reel as an editable HyperFrames/GSAP (or Manim) project - one representative still first, compared with the locked look and checked by a fresh reviewer, then choreographed motion on the measured beats, a motion audit and a fresh motion review - with at most two review rounds per check. Use after the scene plan passes timing, or to repair a shot after feedback.
argument-hint: "[project-dir] [reel-id] [scene-number]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 06 · Shots: one still, then the motion

For each scene in order (`reels/<id>/scene-N/`). Before the first shot, read `craft-look-proof`,
`craft-liveliness`, `craft-hyperframes` (or `craft-manim`) and the look's craft skills from
`style.json`. Read `<reelbay>/reference/tools.md` for the renderer's rules.

## A. Author the still
1. Read `scene-N/timing.json` (frame count, beats on shot frames, `visible_result`, `transition`) and the
   previous scene's last sheet, so the opening continues the eye's path.
2. Name the explanatory action, the source claim, a familiar object or landmark, what changes on which beat
   frame, and what is still visible at the end. Then pick **one representative frame** where the hardest
   subject or the proof is readable (not a title, not a fade).
3. Write the shot: `index.html` (+ CSS/JS/SVG files) with a paused GSAP timeline of exactly
   `duration` seconds, or `shot.py` for Manim. Use original SVG, built in layers with separate groups for
   parts that move. A starter can seed a common action: `reelkit starter <scene> <action> --frame F`
   (fill every `__SLOT__` with original, source-backed art and labels; an art slot written as
   `<!-- __STATE_A_ART__ -->` is replaced whole, comment markers included). Starters are static layouts:
   add the ambient layers and beats yourself. Reuse an approved prop by copying it
   from `reels/<id>/assets/`; save new reusable props there.
4. Check it:
   ```bash
   reelkit still <project>/reels/<id>/scene-N --frame F --compare <style reference png>
   ```
   Read the compare image: occupied space, line weight, texture, palette, type, legibility, caption lane.
   Patch and repeat until it works. Never trace the reference.
5. **Fresh still review** (mode `still`, round 1; `reel-reviewer` in Claude Code, a fresh subagent with
   `<reelbay>/reference/reviewer.md` elsewhere). Fix what it finds, render the same frame, round 2 if it said
   `fix`. After round 2, move on and note what is open.

## B. Choreograph and animate
6. Write `scene-N/choreography.json` before touching the timeline: one `beat` event per planned beat on
   its shot frame (the parts that move, from → to, path, ease, frames, follow-through), `accent`/`camera`
   events so something new starts at least every 2 s, and at least two ambient layers that run the whole
   shot. Then implement it literally on the same seeked timeline (`ReelMotion.track` for multi-pose
   moves, `ReelMotion.drift/sway` for ambience).
7. Render and audit:
   ```bash
   reelkit preview <project>/reels/<id>/scene-N
   ```
   Fix every frozen stretch, gap and silent beat the audit reports (a held proof must still breathe), render
   again. Then read **every** `sheets/page-NN.png` in order and make strips at each beat and the fastest
   action: `reelkit motion <scene>/preview.mp4 --frame <shot_frame>`. Patch the smallest cause of each
   defect, render, and compare the same frames again.
8. **Fresh motion review** (mode `motion`). Fix, re-render, round 2 if needed. The reviewer writes
   `review.json`; when `verdict` is `open` after round 2, append its open issues to
   `reels/<id>/review-notes.json` (`{"remaining": [...]}`) and continue.

Keep the look, the source facts, caption clearance and the narration clock fixed while repairing. When
every scene has a `review.json`, go to `reel-assemble`. Tell the user briefly which shots passed and
what is noted as open.

## Repairing after gate 3
Map each comment's `frame` to its scene (largest `first_frame` ≤ frame), convert to the shot frame
(`frame - first_frame`), make a still or strip there, repair the smallest layer, re-run `preview` and a
round-1 motion review of that shot only.
