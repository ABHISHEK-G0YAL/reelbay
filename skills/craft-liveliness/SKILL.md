---
name: craft-liveliness
description: Reelbay craft skill. Keep every second of a reel visibly alive: dense cue-timed events, ambient motion, acting with anticipation and follow-through, smooth easing by construction, a choreography sheet, and motion language per medium. Read before animating and reviewing motion.
---

> Reelbay adaptation of the Reels service's `reel-liveliness` skill. Where this text names a service tool
> (`inspect_still`, `render_preview`, `inspect_motion`, `review_still`, `read_timeline`, assets, starters,
> choreography), use the reelkit command listed in `../reelbay/reference/tools.md` (section "Names in the craft
> skills"). Paths are relative to this folder; in agents that do not resolve them, start from the folder
> holding this SKILL.md.

# Alive on every frame

A reel is watched on a phone, muted half the time, with a thumb hovering over
"next". A still frame that holds for three seconds reads as a slideshow and
loses the viewer. Plan, animate and review every shot against these rules.

## Density rules

- **A new visual event every 1.5–3 seconds.** An event is something the eye
  registers as new: a prop enters, a state changes, charges migrate, a label
  draws on next to its subject, the camera cuts or pushes to a detail, a
  character reacts. Tie each event to a spoken word or phrase from the
  measured timings in the brief.
- **Nothing is ever frozen.** Between events, keep an ambient layer moving at
  low amplitude: a breathing or idle sway, drifting dust or particles,
  flickering light, slow parallax between background and foreground,
  jittering charge glyphs, a ticking needle. A frozen stretch longer than
  about 0.8 seconds is a defect, including the final hold. The payoff hold
  stays readable but still breathes.
- **Two to four camera setups inside a long shot.** Establish wide, then cut
  or push to the contact point, then pull back to the result. Reframe on the
  beat times. Camera movement supports the action; it never replaces it.
- **Show causes reaching effects.** If the narration says something happens,
  the viewer sees it happen in motion: the hand grips and the spark arcs to
  the finger and the arm recoils, not a hand resting on a bar while text
  appears.

## Acting and motion quality

- **Full action arcs.** Anticipation (wind-up opposite to the move), the
  action itself on an arc rather than a straight slide, overshoot, then
  follow-through and settle. A sweater being pulled off stretches, bunches
  at the neck, the arms lift with it, the hair lifts with static, and it
  springs free; it does not translate upward as a rigid shape.
- **Secondary motion attached to causes.** Fabric ripples, sleeves trail,
  hair lifts, fingers curl one after another when gripping, a jolt shakes
  the arm and the camera for two or three frames, a spark leaves an
  afterglow that fades.
- **Smooth, readable timing.** Fluid beats fast. Most body and prop moves
  take 8–16 frames; camera moves take 12 frames or more; only impacts,
  flashes and sparks may be shorter. Stagger related elements by 2–4 frames
  rather than moving them together. See "Smooth by construction" below for
  the easing rules; a move that jumps most of its distance in one frame
  reads as a glitch, not energy.
- **Layered depth.** Build at least five independently animated layers in a
  shot: background, midground props, focal subject parts, effects, and
  annotation. Animate parts separately (forearm, hand, each finger group;
  sweater body, sleeves, hem) so poses can change.
- **Make the invisible visible.** For physics, draw what the narration
  describes as visible marks: + and − glyphs that jitter, crowd and jump
  across a gap, field lines that draw on with `stroke-dashoffset`, glow
  that pulses on contact, a crackle of jagged lines with a short flash.
  Keep these marks faithful to the source; they illustrate, they do not add
  new facts.

## Smooth by construction

Jerk comes from velocity that jumps between frames. Prevent it while
writing; no later check can redraw it for you.

- **Poses go through one smooth curve.** When a part passes through three
  or more poses (a reach, a grip, a recoil, a camera push and settle), key
  the poses with `ReelMotion.track` from the supplied `reel-motion.js` and
  draw from `ReelMotion.drive`. It keeps velocity continuous through every
  key, never overshoots between keys, and starts and ends at rest. Add an
  explicit overshoot key when you want one. Never interpolate a pose table
  linearly per segment, and never chain separate tweens through poses.
- **Choose the ease by what the element is doing.**
  - Entering from off-frame or from invisible: `out` (`power2.out`,
    `back.out(1.4)`), over at least 8 frames.
  - Leaving: `in`.
  - A visible part or the camera moving from rest to rest: `inOut`, or a
    track.
  - Never start a visible part that is at rest with an `out` ease; it
    starts at full speed.
- **Mirror seams between tweens on the same property.** If one tween ends
  moving (`power2.in`), the next starts with the same family's `out`
  (`power2.out`). If one ends at rest, the next starts with an `in` or an
  `inOut`. Avoid duplicate keys that freeze a moving part for a frame.
- **Ambient motion is continuous.** Use `ReelMotion.drift` or
  `ReelMotion.sway` on the frame number for breathing, hair, dust,
  parallax and camera float, so holds stay alive without pops. Do not gate
  ambient motion to zero at contact; reduce its amplitude smoothly.
- **Cuts.** Open a shot at rest, or continue the previous shot's motion at
  its speed and direction. Never start a camera move at full speed on the
  cut frame. Keep the last half second moving with ambient layers, not
  frozen.

## Choreograph before you code

After the still is approved, write the motion as a choreography sheet before
touching the timeline (`scene-N/choreography.json`):

- **One `beat` event per planned beat, on its frame.** Name the parts that
  move (forearm, wrist, fingers; sweater body, hem, sleeves), the key poses
  from → to, the path (arc, spiral, overshoot), the ease, the duration in
  frames, and the follow-through (what wobbles, trails or settles after).
- **`accent` and `camera` events between beats** so a new visible event
  starts at least every 2 seconds: a reaction, a glyph hopping, a highlight
  flaring, a push-in on the contact point, a pull-back to reveal the result.
- **Ambient layers that run the whole shot** (at least two): each names its
  layer, its micro-motion and a loop period in frames. Examples: hair and
  fabric sway at 40 frames, dust drift at 120, charge glyph jitter at 12,
  line boil at 4, slow background parallax at 180.

Then implement the sheet literally: every event at its frame, every ambient
loop on the same seeked timeline. If you change the motion, update the sheet.
The independent reviewer receives the sheet and checks each event in pixels.

## Motion language by medium

Match micro-motion to the locked look so movement feels native to it:

- **Hand-drawn line (pencil, ballpoint, charcoal, crosshatch, sketchbook,
  stick figure, engraving, stipple):** line boil — redraw or jitter key
  contours every 3–4 frames by 0.5–1.5 px; hatching that draws on with the
  action; smears and speed lines on fast moves. Boil the lines on twos, but
  keep body and prop motion smooth at 30 fps.
- **Paint and wash (watercolour, sumi-e, line-wash, oil, gouache, broken
  colour, storybook):** pigment blooms and edge bleeds on reveals, slow
  wet-sheen drift, brush strokes that sweep in along their stroke
  direction, soft vignette breathing.
- **Paper, collage and print (cut paper, paper theatre, archival scrapbook,
  risograph, halftone, woodblock, vox styles):** hinged parts on pins with
  slight paper flutter and drop shadows that lift on contact; stepped
  motion at 12 fps for props; misregistration that shifts a pixel or two
  on beats; tape and cards that slap in with a small bounce.
- **Flat vector, cel, rubber hose, mid-century, dream glaze:** squash and
  stretch on contacts, gentle `back.out(1.4)` overshoots on entrances,
  bouncy idle loops, long shadows that swing with the subject.
- **Pixel, toy brick, low-poly, isometric:** snap moves to the grid or
  stepped frames, blinking indicator lights, sprite idle cycles of 2–4
  poses, layered modules that slide in on axes.
- **Diagrams, blueprint, chalkboard, math:** strokes that draw on with
  `stroke-dashoffset`, ticking needles and counters, pulsing highlights on
  the live quantity, chalk dust or grid shimmer for ambience; keep the
  reference state fixed so the change reads.

## Techniques that render deterministically

- One paused GSAP timeline, seeked by the renderer. Put ambient loops on the
  same timeline with explicit `repeat` counts that fit the shot, or tween a
  progress value whose setter positions the artwork. Seed any randomness from
  a fixed number, never `Math.random()` at render time.
- SVG groups with `transform-origin` set at joints (shoulder, elbow, wrist,
  knuckles) for rigged limbs; `stroke-dasharray`/`stroke-dashoffset` draw-ons;
  `clipPath` and masks for reveals; `feGaussianBlur` glow filters for sparks;
  gradients and soft shadows for depth.
- An internal cut is a timeline `set` that swaps framing (a scaled and
  translated stage group) on a beat time. Match the subject's screen
  position across the internal cut.
- In Manim, keep an updater-free ambient motion by chaining short `self.play`
  calls with `rate_func=there_and_back` on secondary elements while the main
  animation runs, and never end with a bare `self.wait` longer than 0.8 s.

## Self-check before handing over

After every render, read the motion audit returned by `render_preview` (`reelkit preview <scene>`).
Fix any frozen stretch, gap without a new event, or planned beat with no
visible change before inspecting the sheets again. Then ask: if this frame
were paused at any half-second, would a viewer see that something is
happening and want to see what happens next?
