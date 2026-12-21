"""Original cue-shaped sample: shear a triangle while keeping its base and height."""

from manim import Axes, DOWN, DashedLine, Dot, Line, Polygon, Scene, Text, UP, ValueTracker, always_redraw, linear


class Shot(Scene):
    def construct(self):
        ink, grid, ghost, base_color, moving = "#EEF1DE", "#587267", "#809088", "#72D4B0", "#F5BE68"
        self.camera.background_color = "#13231F"
        axes = Axes(x_range=[0, 4, 1], y_range=[0, 3, 1], x_length=3.45, y_length=2.62,
                    tips=False, axis_config={"color": grid, "include_ticks": True}).shift(DOWN * .28)
        point = axes.c2p
        left, right = point(.55, .4), point(2.55, .4)
        progress = ValueTracker(1.05)

        def apex():
            return point(progress.get_value(), 2.45)

        initial = Polygon(left, right, apex(), color=ghost, stroke_width=2)
        current = always_redraw(lambda: Polygon(left, right, apex(), color=moving,
                                                 fill_opacity=.16, stroke_width=4))
        guide = DashedLine(point(.32, 2.45), point(3.82, 2.45), color=grid, stroke_width=2)
        base = Line(left, right, color=base_color, stroke_width=6)
        height = Line(point(3.82, .4), point(3.82, 2.45), color=base_color, stroke_width=3)
        height_caps = [Line(point(3.73, y), point(3.91, y), color=base_color, stroke_width=3)
                       for y in (.4, 2.45)]

        eyebrow = Text("INVARIANT / 01", color=base_color, font_size=25).scale_to_fit_width(1.68).move_to(UP * 3.03)
        title = Text("Same area", color=ink, weight="BOLD").scale_to_fit_width(3.05).move_to(UP * 2.28)
        deck = Text("Move the peak, not the height.", color=ink).scale_to_fit_width(3.22).move_to(UP * 1.64)
        note = Text("Area = base x height / 2", color=ink).scale_to_fit_width(2.92).move_to(DOWN * 2.32)
        self.add(eyebrow, title, deck, axes, guide, initial, current, base, height, *height_caps,
                 always_redraw(lambda: Dot(apex(), radius=.078, color=moving)), note)

        total = round(SHOT_SECONDS * 30)
        if total < 3:
            self.wait(total / 30)
            return
        setup, hold = max(1, total // 5), max(1, total // 4)
        self.wait(setup / 30)
        self.play(progress.animate.set_value(3.12), run_time=(total - setup - hold) / 30, rate_func=linear)
        self.wait(hold / 30)
