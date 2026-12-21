---
name: craft-manim
description: Reelbay craft skill. Stage source-backed plots, relationships and geometric proofs as Manim Community shots for a vertical reel (one variable at a time, attached markers, readable holds). Read for coordinate-trace scenes and the Manim Visual Proof look.
---

> Reelbay adaptation of the Reels service's `reel-manim` skill. Where this text names a service tool
> (`inspect_still`, `render_preview`, `inspect_motion`, `review_still`, `read_timeline`, assets, starters,
> choreography), use the reelkit command listed in `../reelbay/reference/tools.md` (section "Names in the craft
> skills"). Paths are relative to this folder; in agents that do not resolve them, start from the folder
> holding this SKILL.md.

# Manim for explanatory shots

- Establish the coordinate system and stable objects first. Change one variable at a time. Attach a marker to the actual coordinate/path instead of independently tweening something that is supposed to follow it. Time a source-backed trace to explain its path, not to imply a measured speed the source does not support. Hold the result long enough to read it.
- Use object correspondence, not decorative transitions. Use `Transform` on corresponding geometry, `Create` for a meaningful trace, `ValueTracker` and updaters for a visual dependency, and `Succession` for ordered reveals. A transform between unrelated shapes is not an explanation.
- Stage a proof or dependency in readable states: establish the invariant reference, change the relevant piece, then hold the state that justifies the next step. Give the moving geometry room at its largest extent so it cannot obscure the labels. For a trajectory, derive the point and its trail from the same progress on the curve instead of independently animating a dot and a line.
- Keep axes, scale, viewpoint and colors fixed during before/after comparisons. Label the changed state near the object, not in a second competing block of text. Reserve the bottom for captions.
- Preview the beat you changed rather than rendering the entire lesson after every edit. Check setup, moving state and held result against the assigned source, not just the narration. Recheck a repair from the original setup at the same output frame; animation state from an earlier seek cannot be assumed to carry over.

**Original example:** To explain a distance–time comparison, show the same axes on both beats, move a marker along each supplied trace, then hold at the same elapsed time so the viewer can compare distances. Don't animate two unrelated lines into place or fabricate units the source did not specify.

**Native tool contract:** write `shot.py` defining `class Shot(Scene)` with `construct`. Use Cairo and Manim Community APIs, not ManimGL. The worker injects `SHOT_SECONDS` and sets canvas dimensions and frame rate. Use `Text` for labels; do not call `Tex`/`MathTex`, external programs or assets. Set scene geometry explicitly, reserve bottom space for captions, use whole-frame durations, and finish with a readable hold. Render, inspect all ordered pages, adjust the source and re-render before submission.

**Original runnable example:** a marker and accumulated demonstration curve use the same progress. Replace the illustrative function with source-supported coordinates or a source-backed function. Check that the marker stays attached at the middle sample and that the end hold reads.

```python
from manim import Axes, Dot, Scene, ValueTracker, VMobject, always_redraw, linear

class Shot(Scene):
    def construct(self):
        axes = Axes(x_range=[0, 2, 1], y_range=[0, 4, 1],
                    x_length=3.2, y_length=3.2, tips=False)
        progress = ValueTracker(0)
        def point(x):
            return axes.c2p(x, x * x)
        def trail():
            x = progress.get_value()
            return VMobject(color="#6DE0C3").set_points_as_corners(
                [point(x * i / 40) for i in range(41)])
        dot = always_redraw(lambda: Dot(point(progress.get_value()), color="#FFE681"))
        self.add(axes, always_redraw(trail), dot)
        total = round(SHOT_SECONDS * 30)
        if total == 1:
            self.wait(1 / 30)
        else:
            motion = max(1, total * 2 // 3)
            self.play(progress.animate.set_value(2), run_time=motion / 30, rate_func=linear)
            self.wait((total - motion) / 30)
```

**Typed diagnostics only:** use `plot.trace` with validated sampled coordinates; the prewritten compiler owns that renderer.

## Manim Visual Proof template

Use the [still](../reelbay/styles/catalog/references/manim-visual-proof.png) and [silent scene](../reelbay/styles/catalog/references/manim-visual-proof.mp4) for a visual target, not book content. The [editable Community source](../reelbay/styles/manim_shear_proof.py) demonstrates a triangle changing shape: its horizontal base and vertical height stay put as the apex slides. One tracker drives both the polygon and its point. The initial outline stays visible, the final state holds, and all labels remain above the caption lane.

Work in three states: **name what stays fixed**, **move only the quantity the narration names**, **hold the visible consequence**. On a shared coordinate frame, draw the baseline or initial state quietly and make the changing quantity bright. If the text describes a relationship without numbers, show a labeled schematic, not speculative data. For an original demonstration, use accurate geometry or a source-supported example, not the subject of the still. On a machine without the confined Manim worker, the same staging can be authored with HyperFrames SVG; never execute Python on an unrestricted host.

Scene ideas:

- **Dependency:** establish particle position and a guide, advance one value, and let the marker, projection lines and trace follow the same state. Hold the endpoint and any supported unit.
- **Equivalence:** first show the two complete expressions in `Text`, move corresponding colored terms into alignment at the cue, then hold the reduction. Use separate term objects so punctuation, unmatched terms and units do not disappear.
- **Invariant:** show the shape's reference side or baseline, move one point along a fixed constraint, then hold both outlines with the unchanged quantity still marked.

### Twelve upstream scenes as technique references

These are **ManimGL** examples, not drop-in source. Refer to the relevant scene to understand its action, then use the Community/Cairo equivalents, the current shot's measured cues, and the worker contract above.

| ManimGL example | Technique to apply in Reels |
|---|---|
| [OpeningManimExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L12) | Establish the original grid, apply a source-backed transform, and hold the changed basis. Keep the original frame as a quiet reference. |
| [AnimatingMethods](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L71) | Give one `Mobject.animate` operation a clear meaning; compare before and after placement, not arbitrary morphs. |
| [TextExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L115) | Draw stable `Text` labels and distinguish only the words that carry the contrast. |
| [TexTransformExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L156) | Match corresponding terms using separate `Text` objects and `Transform` or `ReplacementTransform`; no TeX in the worker. |
| [TexIndexing](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L228) | Give a symbol a named mobject and a short `Indicate` on cue rather than indexing TeX glyphs by position. |
| [UpdatersExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L281) | Update the marker and dependent line or label from the same analytic state with `ValueTracker` and `always_redraw`. |
| [CoordinateSystemExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L346) | Map points and their guides with `Axes.c2p` so markers remain glued to their coordinates. |
| [GraphExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L425) | Reveal the source-supported curve, then vary a single graph parameter or comparison point while leaving scales intact. |
| [TexAndNumbersExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L503) | Format values from the same state. Use `Text` for displayed numbers and units, not labels backed by a TeX renderer. |
| [SurfaceExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L570) | If the view clarifies a shape, show agreed projections or a meaningful cross-section; don't assume OpenGL surfaces, camera controls, or lighting are installed. |
| [InteractiveDevelopment](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L650) | Stop at the critical setup, transition and result in the editable draft. Inspect those frames, patch, then re-render; no embedding a console. |
| [ControlsExample](https://github.com/3b1b/manim/blob/fafa083a4fb274bba9cabde0b6e2f50ba6da0622/example_scenes.py#L696) | Turn the control into a drawn indicator tied to a `ValueTracker` and move it on the narration cue; the exported MP4 is not interactive. |

References:
- [Manim Community quickstart](https://docs.manim.community/en/stable/tutorials/quickstart.html), [Scene](https://docs.manim.community/en/stable/reference/manim.scene.scene.Scene.html), and [ValueTracker](https://docs.manim.community/en/stable/reference/manim.mobject.value_tracker.ValueTracker.html).
- [Manim in two minutes](https://www.youtube.com/watch?v=iOL4a9Ek_a0) and [companion precision demo](https://github.com/codehead-01/manim-video-resources/blob/main/PrecisionControl.py): axes and a marker tracing a mathematically defined curve.
- [3Blue1Brown's Manim demo](https://www.youtube.com/watch?v=rbu7Zu5X1zI) and [documented ManimGL workflow](https://github.com/3b1b/videos#workflow): iterate on scene checkpoints; use this idea, not the GL-only tooling or channel artwork.
- [Manim Slides demo](https://www.youtube.com/watch?v=ZZBkvfesKG0) and [quickstart](https://manim-slides.eertmans.be/latest/quickstart.html): compose explanations in beats; replace manual advance with timed holds in a reel.
- [88 Manim Animations](https://www.youtube.com/watch?v=5qj3b7DY5oA), [companion index](https://github.com/mphammer/Manim-Mobjects-and-Animations) and [Manim Community examples](https://docs.manim.community/en/stable/examples.html): choose the smallest animation that makes the relationship clear.
- [Manim Video Resources](https://github.com/codehead-01/manim-video-resources): the triangle and sorting examples keep a reference geometry or baseline steady; labels travel with the objects they identify.
