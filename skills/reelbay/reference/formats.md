# Reelbay project files

```
<project>/
  state.json               gates: {plan, look}, reels: {<id>: {approved}}, approved_at   (reelkit approve / desk)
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

## plan.json
```json
{
  "book": "Title of the book",
  "chapter": "ch01",
  "reels": [
    {
      "id": "ch01-1-diffusion",
      "chapter": "ch01",
      "title": "Why a drop of dye spreads",
      "topic_ids": ["topic_1_1"],
      "objective": "What the viewer learns, or the story beat.",
      "why": "Why these topics make one reel (merge/split decision).",
      "target_seconds": [25, 40],
      "source": [{"topic_id": "topic_1_1", "page_index": 0, "text": "…the passage…"}],
      "script": {"phrases": ["One phrase per caption, 6–10 words.", "…"]},
      "visuals": ["Hook: …", "Change: …", "Result: …"],
      "include": true,
      "notes": "the user's notes from the desk"
    }
  ]
}
```
`id` is the folder name under `reels/` (letters, digits, `-`, `_`). `target_seconds` stays inside 1–120.
`script.phrases`: 1–32 phrases, each ≤165 characters. After gate 1, copy each included reel to
`reels/<id>/script.json` unchanged. `plan.json` holds the current chapter only; `reelkit chapter` moves a
finished chapter's plan to `plans/<chapter id>.json`. `state.json` keeps `chapter` (the current one) and
`chapters.<id>.started_at`; a chapter is finished when every reel whose script has that `chapter` is approved.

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
