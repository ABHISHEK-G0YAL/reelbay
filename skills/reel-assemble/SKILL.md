---
name: reel-assemble
description: Step 07 of reelbay and human gate 3. Builds the master HyperFrames edit on the narration clock (cuts on measured cues, persistent overlays that survive cuts), renders it with the approved shots, muxes the narration and a caption track into final.mp4, verifies the delivery format, has a fresh reviewer check the whole reel, then asks the user to watch and approve it (timestamped comments in the desk). Use after all shots of a reel are reviewed, or after the user's reel feedback.
argument-hint: "[project-dir] [reel-id]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 07 · Master edit, final reel and gate 3

Read `craft-master` and `craft-look-proof` (Assemble and inspect).

1. **Scaffold** (once): `reelkit master <project>/reels/<id> --scaffold` writes `master/index.html` with
   one `<div data-reel-scene="N" data-start-cue="C">` slot per scene (cue 0 for the opening).
2. **Edit.** Move a cut by changing its `data-start-cue` (a later shot holds its first frame, an earlier
   one holds its last; children never restart or speed up). Put recurring artwork, a pointer, an axis or a
   useful annotation outside the slots when it should carry attention across a cut, timed with
   `reelCue(C)` on `window.__timelines.reel`. Use this only when it helps the explanation. Approved Manim
   clips are read-only; change a browser shot in its own `scene-N/` files.
3. **Render, mux and verify:**
   ```bash
   reelkit master <project>/reels/<id>
   ```
   It writes `master/preview.mp4`, sheets (every 0.5 s and both sides of each cut, captions drawn on),
   `master/audit.json`, `final.mp4` (H.264 + AAC + a selectable English caption track, 720x1280, 30 fps)
   and `verify.json`. Read every sheet. Make strips at each cut (`reelkit motion master/preview.mp4
   --frame <cut>`) and check the hand-off, caption clearance at cue starts and holds, the opening second and
   the closing proof. Patch the smallest file, render again.
4. **Fresh master review** (mode `master`), at most two rounds; open issues go to `review-notes.json`.
5. **Gate 3.** Open `http://127.0.0.1:4880/#reels` for the user (start the desk if needed). Say: the reel's
   length, its scenes, the verify result, and what the reviewer left open. The user plays it with captions,
   presses C to comment at a moment, then saves "needs changes" or approves.
   - `feedback.json` with `verdict: changes`: for each comment, find the scene and shot frame (see
     `reel-shots`, Repairing), fix, re-preview the shot, re-render the master, and ask again. A script change
     means new narration: go back to `reel-voice` for this reel (ask before deleting the old take), then
     re-run `reel-scenes` timing and repair the shots whose cues moved.
   - Approved (desk sets `reels.<id>.approved`; or `reelkit approve <project> reel:<id>` after the user
     says so in chat): report where `final.mp4` is and move to the next reel's `reel-voice`.
6. **When every reel of the chapter is approved**, list the chapter's finished files and their lengths, then
   ask one yes/no question (AskUserQuestion where available): "Chapter <n> is done. Start chapter <n+1>,
   <title>?" (`reelkit chapter <project>` shows which is next). On yes: `reelkit chapter <project> next`,
   then `reel-plan` for it. On no, stop; the next run of `reelbay` asks again. Never start a chapter before
   the previous one is finished, unless the user asks (`--force`).
