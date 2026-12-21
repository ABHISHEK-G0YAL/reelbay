---
name: craft-look-proof
description: Reelbay craft skill. Prove each shot's look from one rendered still compared with the locked style, then check the action in motion and in the full edit. Read before drawing a still and before assembling.
---

> Reelbay adaptation of the Reels service's `reel-look-proof` skill. Where this text names a service tool
> (`inspect_still`, `render_preview`, `inspect_motion`, `review_still`, `read_timeline`, assets, starters,
> choreography), use the reelkit command listed in `../reelbay/reference/tools.md` (section "Names in the craft
> skills"). Paths are relative to this folder; in agents that do not resolve them, start from the folder
> holding this SKILL.md.

# One still, then the edit

## Author the shot

1. Pick the explanatory action first: show a comparison, a cause reaching an effect, a relationship traced, or a detail revealed. Name the source claim, a familiar object or stable landmark, what physically changes on the measured speech cue, and what the viewer can still see at the end. Use the chosen look to depict that action, not as the action itself.
2. Pick **one representative frame** where the hardest subject or proof is readable, not a title or a fade. Inspect it with `inspect_still(frame)` (`reelkit still <scene> --frame F --compare <ref>`). For styled shots, the primary reference is on the left and the rendered frame is on the right. Compare occupied space, line weight, texture and legibility; the divider marks are quarter-height guides. If the reference has padding, judge its composition inside the image. Use the second reference only as supporting evidence. Patch and inspect again if the layout needs it. Never trace the reference or infer motion, timing or facts from it.
3. If the still works, ask a fresh reviewer (`reel-reviewer`, mode `still`) to check the frame you inspected. If it returns a fix, revise the artwork, inspect the new still and submit it once more (round 2). When the still check is done, animate the action and run `reelkit preview <scene>`. Inspect the current sheets and the exact action against the measured cue; if anything is wrong, patch, render and inspect again before handing the motion to the reviewer. If no fresh reviewer can be started, do a separate self-review pass from the files alone and record the approved still frame in `review.json`, noting that the review was not independent. Manim shots render the whole clip to sample a still.

## Assemble and inspect

- Keep the opening visual question, the proof shot, and a readable held result. For an editorial reveal, establish the whole object first and cut to its relevant detail at the spoken cue; preserve a feature that tells the eye where it landed. In a mathematical scene, make the movement and annotations follow one variable rather than independent tweens.
- Keep the continuous narration and verified scene source. The master has no per-scene approval tool; `inspect_still` there helps check staging with captions. Review the motion around cuts and describe what visibly changes and what stays fixed before inferring the cause. Fix the smallest cause of a concrete defect; inspect the same time again. A still checks the look, not continuous motion or sound.

## Source references

These are references for the method. Reels uses its own tools, assets and renderers.

- [Animate: reusable look recipe](https://github.com/cth9191/animate/blob/7e5eb56feb2dd573f890e1b7b34748af43d58263/plugins/animate/skills/animate/new-style.md#L16-L43), [Animate: proportion comparison](https://github.com/cth9191/animate/blob/7e5eb56feb2dd573f890e1b7b34748af43d58263/plugins/animate/skills/animate/tools/compare.mjs#L2-L7), and [Anidoodle: one look proof and fresh review](https://github.com/alexgreensh/anidoodle/blob/4c782c89199ed27ab6394b9b1a744eb61e9fc159/skills/anidoodle/references/working-method.md#L7-L32).
- [Huashu: explanatory actions separate from looks](https://github.com/alchaincyf/huashu-art-motion/blob/a6fccc853406f7e5ba844010098817ec31164ffd/SKILL.md#L13-L30), [Brag: storyboard-to-HyperFrames handoff](https://github.com/latent-spaces/brag/blob/06379432a9243c951dfcc051153be18d2d261044/skills/brag/SKILL.md#L92-L136), and [Lemo Opuscar: motion as part of the treatment](https://github.com/lemomo-ai/lemo-opuscar/blob/439b98af08b04400f8fd8a8dd19cd773c0c96532/DIRECTOR.md#L44-L66).
- [Vox Director: wide-to-detail beats](https://github.com/Alisa0808/vox-director/blob/6a85a7c341610442a6a5b1885e6e0217ab82a11f/SKILL.md#L45-L137), [rea-video: observation vs. inference](https://github.com/JuneYaooo/rea-video/blob/684c5ac5df231225f8d601d2fe68c4dbb907493f/skills/rea-video/SKILL.md#L29-L58), and [ManimGL: single-state mathematical motion](https://github.com/3b1b/manim/blob/master/example_scenes.py).
