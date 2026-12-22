# Reelbay project files

```
<project>/
  state.json               gates: {plan, look}, reels: {<id>: {script: approved|changes, approved}}, approved_at
                           (reelkit approve / desk; gates.plan is true only while no script waits)
  events.log               what the desk saved, one JSON line per event
  book/                    from pdf_topics.py: original.pdf, interactive.pdf, topics.json
  book-pages.json          only if pdf_topics.py found no structure (reelkit pdftext)
  plan.json                GATE 1: the reels, their sources and scripts
  look/choice.json         the look the user picked in the desk
  look/proof-N/            a proof shot (index.html …) in the chosen look
  look/proof-N.png         its compare still (reference left, render right) shown in the desk
  look/feedback.json       the user's notes on the proof {notes, approved}
  style.json               GATE 2: the locked look (reelkit look)
  reels/<id>/
    script.json            this reel's entry from plan.json (input to narrate.py)
    narration/             narration.wav, captions.vtt, alignment.json (narrate.py; never edited by hand)
    scene-plan.json        the director's plan (you write it)
    assets/                reusable original SVGs for this reel (copy into a scene folder to use)
    scene-N/
      timing.json          frame range, cues and beats on shot frames (reelkit timing; do not edit)
      choreography.json    the motion sheet you write before animating
      index.html …         a HyperFrames shot (HTML/CSS/JS/SVG, ≤16 files, ≤96 KB each), or
      shot.py              a Manim Community shot (class Shot(Scene))
      stills/              still-FFFF.png, compare-FFFF.png, motion-FFFF.png
      preview.mp4, sheets/page-NN.png, audit.json     (reelkit preview)
      review.json          the reviewer's verdicts
    master/index.html …    the master edit; preview.mp4, sheets/, audit.json (reelkit master)
    final.mp4              720x1280 30 fps H.264 + AAC + caption track (reelkit master)
    verify.json            the delivery check of final.mp4
    review-notes.json      reviewer issues still open after two rounds, for the user
    feedback.json          GATE 3: the user's timestamped comments and verdict
```

## chapters/<chapter>/batch-<n>/ (planning one batch, as document-reels does)
```
source.json      reelkit batch: {"chapter", "batch", "topics": [{"id": "topic-1", "title", "blocks": [{"id", "page_index", "text"}]}]}
working.json     you: {"topic-1": "unrestricted working narration", …}   (the timing evidence)
layout.json      you: {"reels": [{"title", "objective", "rationale", "block_ids": [1, 2, …]}]}
estimates.json   reelkit layout: seconds per topic at 150 wpm
```
Blocks are numbered from 1 inside each batch. Topics hold at most 24 blocks / 12,000 characters; a batch at
most 4 topics / 40,000 characters / 100 blocks (`scripts/plan_rules.py`).

## plan.json (written by `reelkit layout`, scripts filled in by you)
```json
{
  "book": "Title of the book",
  "chapter": "ch01",
  "reels": [
    {
      "id": "ch01-01-the-perfectly-normal-dursleys",
      "chapter": "ch01",
      "batch": 1,
      "title": "The Perfectly Normal Dursleys",
      "topic_ids": ["topic-1"],
      "objective": "What the viewer learns, or the story beat.",
      "why": "The layout rationale (keep, merge or split decision).",
      "merge": false, "split": true,
      "target_seconds": [25, 80],
      "source": [{"topic_id": "topic-1", "block_id": 1, "page_index": 1, "text": "…the block…"}],
      "script": {"phrases": ["One phrase per caption, 6–10 words.", "…"]},
      "visuals": ["Hook: …", "Change: …", "Result: …"],
      "include": true,
      "notes": "the user's notes from the desk, or review notes left after round 2"
    }
  ]
}
```
`id` is the folder name under `reels/`. `target_seconds` comes from the layout check: 25–80 for a split part,
0.8–1.2 × the topic's working-narration estimate for a kept topic. `script.phrases`: 1–30 phrases, each ≤165
characters, inside the target at 150 wpm (`reelkit scriptcheck`). After a batch's gate, copy its included
reels to `reels/<id>/script.json` unchanged. `plan.json` holds the current chapter (all its batches so far);
`reelkit chapter` moves a finished chapter's plan to `plans/<chapter id>.json`. `state.json` keeps `chapter`
and `chapters.<id>` = `{started_at, batches, planned_batches}`; a chapter is finished when every batch is laid
out and every reel is approved.

## style.json (written by `reelkit look`)
`{id, name, summary, family: reels|vox|manim|anidoodle|custom, colors?, direction, references: [png…],
craft_skills: [...], locked_at}`. For Custom: `direction` is the user's words and `references` their stills.

## scene-plan.json (you write it; `reelkit timing` checks it)
```json
{
  "visual_thread": "What carries the eye from hook to payoff.",
  "scenes": [
    {
      "title": "Drop lands",
      "renderer": "hyperframes",
      "treatment": "cutout | diagram | vector-deformation | coordinate-trace",
      "first_cue": 1,
      "source_topic_ids": ["topic_1_1"],
      "assets": ["tank side view", "pipette", "dye dots"],
      "visible_result": "What the last frame proves.",
      "transition": "Why the cut lands here and what the eye follows across it.",
      "beats": [
        {"cue": 1, "word": null, "action": "Pipette tilts in and a drop falls toward the left corner."},
        {"cue": 1, "word": 5, "action": "The drop splashes into the corner; a ring ripples out."}
      ]
    }
  ]
}
```
Cues are the 1-based phrases of `alignment.json`; `word` is the 1-based word inside that cue where the event
lands (null = the cue's first word). A scene runs from its first cue until the next scene's first cue.
Rules `timing` enforces: 1–12 scenes; first scene starts at cue 1; first cues increase; each scene's first
beat is on its first cue at word 1; beats strictly increase and stay in the scene; no stretch longer than
the hold limit (3 s, or the narration's own longest pause) without a beat, end included; a shot that spans
several cues lasts at most 8 s; the last scene has a payoff beat in the final third of the cues.
`renderer: "manim"` needs macOS and Manim (see `reelkit doctor`).

## timing.json (reelkit timing)
`{scene, renderer, width, height, fps, first_frame, frame_count, first_frame_seconds, duration, cues,
cue_text, beats: [{cue, word, spoken_word, at_seconds, shot_frame, action}], visible_result, transition,
treatment}`. The shot's own clock starts at 0 = `first_frame` of the reel; put each beat at its
`shot_frame / 30` seconds. HyperFrames: `data-duration` = `duration`. Manim: `SHOT_SECONDS` is injected.

## choreography.json (you write it before animating)
```json
{"events": [{"frame": 29, "kind": "beat|accent|camera", "parts": ["drop", "ring"],
             "from": "drop above corner", "to": "drop merged, ring at r=60", "path": "arc",
             "ease": "power2.in then power2.out", "frames": 10, "follow_through": "ring fades over 12 frames"}],
 "ambient": [{"layer": "dots", "motion": "jitter 2px", "period_frames": 12}]}
```

## review.json (the reviewer writes it)
```json
{"still": {"round": 1, "frame": 120, "verdict": "pass|fix", "issues": [{"where": "compare-0120 right, upper third",
            "seen": "…", "fix": "…"}]},
 "motion": {"round": 1, "verdict": "pass|fix", "checked": ["page-01 #3", "motion-0029"], "issues": []},
 "verdict": "pass|open"}
```
`verdict` is `pass` when the motion check passed; `open` when round two still found issues (copy them into
`review-notes.json`).

## review-notes.json
`{"remaining": ["scene 2, 7.5 s: arrows overlap the caption box", "…"]}`. The desk shows them at gate 3.

## feedback.json (desk, gate 3)
`{"comments": [{"t": 9.4, "frame": 282, "text": "…"}], "overall": "…", "verdict": "changes|approved", "at": "…"}`.
`t` is seconds on the final reel; find the scene whose `first_frame ≤ frame` is largest
(`scene-N/timing.json`).
