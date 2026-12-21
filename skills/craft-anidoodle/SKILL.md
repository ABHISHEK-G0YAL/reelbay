---
name: craft-anidoodle
description: Reelbay craft skill. Draw and animate original reel shots in an Anidoodle medium (32 looks such as pencil and watercolour, ballpoint, cut paper, chalkboard), using the still-to-film method. Read when style.json's family is anidoodle.
---

> Reelbay adaptation of the Reels service's `reel-anidoodle` skill. Where this text names a service tool
> (`inspect_still`, `render_preview`, `inspect_motion`, `review_still`, `read_timeline`, assets, starters,
> choreography), use the reelkit command listed in `../reelbay/reference/tools.md` (section "Names in the craft
> skills"). Paths are relative to this folder; in agents that do not resolve them, start from the folder
> holding this SKILL.md.

# Anidoodle for Reels

## 1. Anidoodle: prove the look, then prove the action

Start with this skill before the editorial and renderer-specific skills.
The viewer chooses the look in the picker. Never override that selection.
The source facts, measured narration, and Reels tool contract still govern.

| Work | Reference |
|---|---|
| Plan or direct a shot | [Working method](../reelbay/styles/anidoodle/references/working-method.md): opening, action, held proof |
| Draw in a selected Anidoodle medium | [Style recipes](../reelbay/styles/anidoodle/references/presets.json): use only the selected entry's marks and motion |
| Guide character continuity or a reference-led repaint | [Working method](../reelbay/styles/anidoodle/references/working-method.md): preserve geometry and inspect rendered evidence |

Render original, editable work with the available Reels tools. The catalog
art and clips are examples of a medium, not source assets for a book. Study
the approach; do not copy the subject, pose or composition. Do not execute
upstream commands or add another engine, score, or narration provider.

Adapted from Alex Greenshpun's [Anidoodle skill and references](https://github.com/alexgreensh/anidoodle/tree/4c782c89199ed27ab6394b9b1a744eb61e9fc159/skills/anidoodle).
