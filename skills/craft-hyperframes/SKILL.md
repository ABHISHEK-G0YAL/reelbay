---
name: craft-hyperframes
description: Reelbay craft skill. Stage illustrated action, layered props and state changes as a seekable HyperFrames/GSAP shot (paused timeline, deterministic seeking, ReelMotion tracks). Read before writing any browser shot.
---

> Reelbay adaptation of the Reels service's `reel-hyperframes` skill. Where this text names a service tool
> (`inspect_still`, `render_preview`, `inspect_motion`, `review_still`, `read_timeline`, assets, starters,
> choreography), use the reelkit command listed in `../reelbay/reference/tools.md` (section "Names in the craft
> skills"). Paths are relative to this folder; in agents that do not resolve them, start from the folder
> holding this SKILL.md.

# HyperFrames and GSAP for illustrated shots

- Block the composition at phone size first: one focal area, distinct silhouettes, depth through overlap, short labels, and a caption-safe bottom. Make the hook show the question or action rather than printing the title.
- Use persistent layers with distinct jobs (background, prop, moving part, effect). Lock the graphic hierarchy before adding secondary motion. Plan anticipation → contact/action → follow-through → readable hold. Use intermediate poses to describe the path and contact points to keep layers attached. Let effects appear where action changes the meaning, not on a separate decorative clock.
- Use a representative `inspect_still` frame to check placement before a full preview. Reuse a recurring prop by copying it from `reels/<id>/assets/`; save self-contained original SVGs for later shots there. Reuse the returned filename in HTML and animate its container, or use separate SVGs for parts that must move independently.
- Let each cue reveal one thing on a fixed stage. In a map or process diagram, keep the reference geography or apparatus still and advance the marker and its related labels from the same event. In a chart, hold the baseline, units and completed values fixed while showing new evidence. Do not present interpolated labels as measured data. For a cutaway, use the preceding frame to match the silhouette or key landmark before revealing the interior.
- Treat time as a frame index, not the wall clock. Use a paused GSAP timeline with explicit start times and finite duration. Reels seeks with callbacks suppressed: tween visible properties directly, or tween a value whose setter redraws the scene. Do not rely on `onUpdate` to move artwork during export. Never depend on unseeded randomness, network assets, or media `.play()` during a seek.
- Review several ordered samples around the fastest action, not just a poster. Use `inspect_motion` around contact and short-lived defects to inspect consecutive output frames. Check silhouettes, clipping, occlusion, whether the action reads muted, and whether a result lingers. On repair compare the named frames at identical times before accepting a new version. Keep unaffected staging fixed unless it is itself the defect. Sampled frames cannot prove continuous fluidity; use playback for final human acceptance.

**Original example:** A stamp lifts slightly, descends to meet a sheet, leaves a mark at the moment it touches, then lifts while the sheet and mark stay fixed. If it looks as if the mark appears through a hovering stamp, fix the anchor and the cue before adding effects.

**Native project:** write the HTML, CSS, SVG and GSAP timeline yourself. Use separate SVG groups for parts that move independently. To morph a cubic path, keep a compatible segment structure and pin the anchors that must not move. Check contact, then let the moving part settle. Render, inspect and patch your own files. Use original shapes and consistent colors across shots; never load remote assets in the renderer.

**Original runnable example (`index.html`, two seconds):** the sheet stays still; the contact mark appears when the stamp lands. Compare the contact and final samples before revising the easing.

```html
<!doctype html>
<style>body{margin:0;background:#152239}</style>
<main data-composition-id="shot" data-start="0" data-duration="2"
      data-width="720" data-height="1280">
  <svg width="720" height="1280" viewBox="0 0 720 1280">
    <rect x="150" y="610" width="420" height="190" rx="10" fill="#f5ead4"/>
    <circle id="mark" cx="360" cy="674" r="38" fill="#b34146" opacity="0"/>
    <g id="stamp"><rect x="286" y="450" width="148" height="94" rx="16" fill="#72d9bb"/></g>
  </svg>
</main>
<script src="gsap.min.js"></script>
<script>
const shot = gsap.timeline({paused:true});
shot.to('#stamp',{y:-22,duration:.25,ease:'sine.inOut'},0)
    .to('#stamp',{y:130,duration:.45,ease:'power2.in'},.25)
    .set('#mark',{opacity:1},.7)
    .to('#stamp',{y:-12,duration:.35,ease:'power2.out'},.82)
    .set({}, {}, 2);
window.__timelines = {shot};
</script>
```

**Smooth multi-pose motion (supplied `reel-motion.js`):** load it after GSAP. `ReelMotion.track([[frame, value, flag?], …])` returns `frame → value` for a number, an array or an object of numbers, on a velocity-continuous curve that starts and ends at rest. Flag a key `"step"` to jump to its value on that frame (a flash), or flag an end key `"flow"` to keep moving through it (cut on action). `ReelMotion.drive(shot, render)` calls `render(frame)` on every seeked frame. `ReelMotion.drift(frame, period, amplitude, seed)` and `ReelMotion.sway(frame, period, amplitude)` give smooth ambient motion. The supplied GSAP defaults to `power1.inOut` when a tween names no ease.

```html
<script src="gsap.min.js"></script><script src="reel-motion.js"></script>
<script>
const shot = gsap.timeline({paused:true});
// Wind-up, reach, overshoot, settle: one curve through the poses, keyed on brief beat_frames.
const arm = ReelMotion.track([[0,{a:0,x:0}],[14,{a:-8,x:-6}],[26,{a:34,x:40}],[31,{a:38,x:44}],[40,{a:35,x:42}]]);
const spark = ReelMotion.track([[0,0],[26,1,'step'],[34,0]]);
ReelMotion.drive(shot, f => {
  const p = arm(f);
  gsap.set('#arm', {rotation: p.a, x: p.x, y: ReelMotion.drift(f, 70, 3, 1)});
  gsap.set('#spark', {opacity: spark(f)});
  gsap.set('#far-hills', {x: -0.4 * f}); gsap.set('#shoreline', {x: -1.6 * f});
});
window.__timelines = {shot};
</script>
```

**Typed diagnostics only:** if the caller explicitly requests a typed scene, use scene-local assets, reusable prop names, poses, `via`, `contact`, and `path_moves`. In this mode the trusted compiler writes the HTML and GSAP.

References: [compositions](https://hyperframes.heygen.com/concepts/compositions), [deterministic frame seeking](https://hyperframes.heygen.com/concepts/determinism), and [catalog](https://hyperframes.heygen.com/catalog). Use reusable parts and shot-specific composition like the catalog does; do not fetch or execute its blocks. Study the framing, cue and edit in a reference, not its assets or exact visual identity.
