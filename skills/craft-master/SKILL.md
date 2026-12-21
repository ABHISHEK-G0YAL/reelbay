---
name: craft-master
description: Reelbay craft skill. Author and repair the master HyperFrames edit on the measured narration clock: scene slots, cue-timed cuts, persistent overlays across cuts, caption checks. Read before the master edit.
---

> Reelbay adaptation of the Reels service's `reel-master` skill. Where this text names a service tool
> (`inspect_still`, `render_preview`, `inspect_motion`, `review_still`, `read_timeline`, assets, starters,
> choreography), use the reelkit command listed in `../reelbay/reference/tools.md` (section "Names in the craft
> skills"). Paths are relative to this folder; in agents that do not resolve them, start from the folder
> holding this SKILL.md.

# The editable master composition

- Read `master/index.html` and every `scene-N/timing.json` before editing. The root is a 720x1280 HyperFrames composition named `reel`; `window.__timelines.reel` must be a paused GSAP timeline. Keep exactly one `<div data-reel-scene="N" data-start-cue="C"></div>` per scene, in order. Cue `0` is the opening; later cuts must use increasing measured phrase numbers.
- Use `reelCue(C)` for the absolute time of a spoken phrase on the 30 fps output clock. Move a cut by changing its `data-start-cue` in the root. A child stays on its original narration clock, with a hold at either end if the cut is extended; it does not restart or speed up. Read and patch `scene-N/` files if the new entrance needs a different action or framing. Approved Manim clips are read-only.
- Keep recurring artwork, an axis or a useful annotation outside the scene slots when it should survive a cut. Use named DOM/SVG layers and edit their layout in CSS. For example, put an original SVG trace pointer after the slots and drive it with `window.__timelines.reel.to('#pointer', {x: 120, duration: .4}, reelCue(3) - .2)`. The pointer keeps moving when the scene underneath changes. Only use this when carrying attention across the cut helps the explanation.
- Stage the edit in the locked book look. For an editorial treatment, use a quiet backdrop, foreground and midground cutouts or instrument panels with recognizable shapes, large type for the claim, and one accent colour for the focal point. For a different look, follow its own staging, typography, and texture rules. A diagram can take over the frame when it is the clearest evidence. Establish the subject before the narrated reveal, then hold the readable result. Use original shapes and assets, not a reference video's artwork, fonts, branding or layout.
- Check the caption area at cue starts, holds and both sides of each cut. `inspect_still` and `inspect_motion` include the measured captions as a review overlay. Reposition the essential label or subject in source; never remove or shorten captions to pass review.
- Render and inspect the newest assembled preview. Read every numbered sheet, and call `inspect_motion` (`reelkit motion <video> --frame F`) at every cut frame (the CUT samples on the master sheets) (or the main action in a single scene). If a cut or overlay is wrong, patch the smallest file, render again, and revisit the same output frame and its neighbors. The WAV and VTT remain unchanged. Do not infer audible quality or continuous playback from frame evidence.
