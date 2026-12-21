---
name: reel-voice
description: Step 04 of reelbay. Records one continuous British English Qwen3 narration take for a reel's approved script, applies the whole-take tempo, and force-aligns every phrase and word, producing narration.wav, captions.vtt and alignment.json, the clock every later step is timed to. Use after the look is approved, per reel.
argument-hint: "[project-dir] [reel-id]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 04 · Narration (the edit clock)

```bash
python3 "<reelbay>/scripts/narrate.py" <project>/reels/<id>/script.json <project>/reels/<id>/narration
```
- One take of the whole script with the pinned Qwen3-TTS VoiceDesign voice (an adult woman, contemporary
  southern British English, relaxed and clear), sped up as a whole by 1.2× by default (never above 1.4×;
  `--tempo 1.0` keeps the native pace). If 1.2× would undershoot the planned range, the native take is kept.
- Qwen3 forced alignment gives each phrase (caption cue) and each word a start and end time.
- Takes ~1 minute for 30 s of speech on Apple silicon; the first run downloads the models.
- The output folder must be new. To redo a take (script changed, or the user disliked it), ask before
  deleting the old `narration/` folder, then run again. Never edit the WAV, VTT or alignment by hand: every
  later step trusts them.

Report: measured length vs `target_seconds`, the tempo used, any warnings from `alignment.json`, and the
number of cues. A take outside the planned range is still delivered as spoken; mention it. Length was
approved with the script, so do not rewrite the script just to hit a number unless the user asks.

Then go to `reel-scenes`.
