/* ReelMotion: smooth, seek-safe keyframe motion for Reels shots. Supplied by the renderer as reel-motion.js.
 *
 * track(keys) interpolates [frame, value, flag?] keys with a monotone cubic (Fritsch–Carlson) curve, so
 * velocity is continuous through every key, nothing overshoots between keys, and a run starts and ends at
 * rest unless its endpoint key is flagged "flow". A "step" key jumps to its value on its frame (flashes, cuts).
 * drive(timeline, render) calls render(frame) for every seeked frame without relying on suppressed callbacks.
 */
(function (global) {
  "use strict";
  const FPS = 30;
  const finite = value => typeof value === "number" && Number.isFinite(value);

  function layout(value) {
    if (finite(value)) return {size: 1, flat: v => [v], build: a => a[0]};
    if (Array.isArray(value) && value.every(finite)) {
      return {size: value.length, flat: v => v.slice(), build: a => a.slice()};
    }
    if (value && typeof value === "object") {
      const names = Object.keys(value);
      if (names.length && names.every(name => finite(value[name]))) {
        return {size: names.length, flat: v => names.map(name => v[name]),
                build: a => Object.fromEntries(names.map((name, i) => [name, a[i]]))};
      }
    }
    throw new Error("ReelMotion keys need a number, an array of numbers, or an object of numbers.");
  }

  function slopes(xs, ys, flowStart, flowEnd) {
    const n = xs.length;
    const h = [], d = [], m = new Array(n).fill(0);
    for (let i = 0; i < n - 1; i++) {
      h.push(xs[i + 1] - xs[i]);
      d.push((ys[i + 1] - ys[i]) / h[i]);
    }
    for (let i = 1; i < n - 1; i++) {
      if (d[i - 1] * d[i] > 0) {
        const a = 2 * h[i] + h[i - 1], b = h[i] + 2 * h[i - 1];
        m[i] = (a + b) / (a / d[i - 1] + b / d[i]);
      }
    }
    if (flowStart && n > 1) m[0] = d[0];
    if (flowEnd && n > 1) m[n - 1] = d[n - 2];
    return m;
  }

  function curve(keys, shape) {
    const xs = keys.map(key => key[0]);
    const columns = Array.from({length: shape.size}, (_, c) => keys.map(key => shape.flat(key[1])[c]));
    const tangents = columns.map(ys => slopes(xs, ys, keys[0][2] === "flow", keys[keys.length - 1][2] === "flow"));
    return frame => {
      if (keys.length === 1 || frame <= xs[0]) return columns.map(ys => ys[0]);
      const last = xs.length - 1;
      if (frame >= xs[last]) return columns.map(ys => ys[last]);
      let i = 0;
      while (frame > xs[i + 1]) i++;
      const span = xs[i + 1] - xs[i], t = (frame - xs[i]) / span, t2 = t * t, t3 = t2 * t;
      const h00 = 2 * t3 - 3 * t2 + 1, h10 = t3 - 2 * t2 + t, h01 = -2 * t3 + 3 * t2, h11 = t3 - t2;
      return columns.map((ys, c) => h00 * ys[i] + h10 * span * tangents[c][i] +
        h01 * ys[i + 1] + h11 * span * tangents[c][i + 1]);
    };
  }

  function track(keys) {
    if (!Array.isArray(keys) || !keys.length) throw new Error("ReelMotion.track needs at least one key.");
    const shape = layout(keys[0][1]);
    let previous = -Infinity;
    keys.forEach(([frame, value, flag]) => {
      if (!finite(frame) || frame <= previous) throw new Error("ReelMotion key frames must strictly increase.");
      if (flag !== undefined && flag !== "step" && flag !== "flow") {
        throw new Error('ReelMotion key flags are "step" or "flow".');
      }
      if (layout(value).size !== shape.size) throw new Error("Every ReelMotion key needs the same value shape.");
      previous = frame;
    });
    const runs = [];
    keys.forEach(key => {
      if (!runs.length || key[2] === "step") runs.push([]);
      runs[runs.length - 1].push(key);
    });
    const curves = runs.map(run => ({start: run[0][0], at: curve(run, shape)}));
    return frame => {
      let index = 0;
      while (index + 1 < curves.length && frame >= curves[index + 1].start) index++;
      return shape.build(curves[index].at(frame));
    };
  }

  function compositionFrames() {
    const root = document.querySelector('[data-composition-id="shot"]') || document.querySelector("[data-composition-id]");
    const seconds = Number(root && root.dataset.duration);
    if (!finite(seconds) || seconds <= 0) throw new Error("ReelMotion.drive needs frames or a composition data-duration.");
    return Math.max(1, Math.round(seconds * FPS));
  }

  function drive(timeline, render, frames) {
    const count = frames === undefined ? compositionFrames() : frames;
    if (!Number.isInteger(count) || count < 1) throw new Error("ReelMotion.drive needs a positive whole frame count.");
    let current = 0;
    const clock = {
      get frame() { return current; },
      set frame(value) { current = value; render(value); },
    };
    render(0);
    timeline.to(clock, {frame: count - 1, duration: (count - 1) / FPS, ease: "none", lazy: false}, 0);
    return clock;
  }

  function seedPhase(seed, salt) {
    const x = Math.sin((seed + 1) * 12.9898 + salt * 78.233) * 43758.5453;
    return (x - Math.floor(x)) * Math.PI * 2;
  }

  // Smooth periodic sway for idle loops.
  const sway = (frame, period, amplitude, phase = 0) => amplitude * Math.sin(2 * Math.PI * (frame / period + phase));

  // Smooth non-repeating drift for breathing, hair, dust and camera float; deterministic per seed.
  const drift = (frame, period, amplitude, seed = 0) => amplitude * (
    0.62 * Math.sin(2 * Math.PI * frame / period + seedPhase(seed, 1)) +
    0.38 * Math.sin(2 * Math.PI * frame / (period * 1.618) + seedPhase(seed, 2)));

  const mix = (a, b, amount) => a + (b - a) * amount;

  global.ReelMotion = Object.freeze({FPS, track, drive, sway, drift, mix});
})(window);
