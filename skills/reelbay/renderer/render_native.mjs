import { spawn } from "node:child_process";
import { once } from "node:events";
import { createReadStream } from "node:fs";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { Readable } from "node:stream";
import { finished, pipeline } from "node:stream/promises";

// playwright-core is passed by path so the pack works wherever its node_modules lives (see reelkit.py doctor).
const [chrome, ffmpeg, gsap, playwrightDir, frameCount, still] = process.argv.slice(2);
const { chromium } = await import(pathToFileURL(join(playwrightDir, "index.mjs")).href);
const count = Number(frameCount);
const stillFrame = still === undefined ? null : Number(still);
if (!Number.isInteger(count) || count < 1 || count > 4500) {
    throw new Error("Invalid preview frame count.");
}
if (stillFrame !== null && (!Number.isInteger(stillFrame) || stillFrame < 0 || stillFrame >= count)) {
    throw new Error("The still frame must be inside the shot.");
}
const chunks = [];
let bytes = 0;
for await (const chunk of process.stdin) {
    bytes += chunk.length;
    if (bytes > 16 * 1024 * 1024) throw new Error("Animation source bundle is too large.");
    chunks.push(chunk);
}
const { files, master } = JSON.parse(Buffer.concat(chunks));
const mime = { html: "text/html", css: "text/css", js: "application/javascript", svg: "image/svg+xml" };
const origin = "http://reels.invalid";
const csp = [
    "sandbox allow-scripts allow-same-origin",
    "default-src 'none'",
    `script-src ${origin} 'unsafe-inline'`,
    `style-src ${origin} 'unsafe-inline'`,
    `img-src ${origin} data:`,
    master ? `frame-src ${origin}` : "frame-src 'none'",
    "base-uri 'none'",
    "form-action 'none'",
].join("; ");
const assets = new Map(Object.entries(files));
// GSAP's stock default ease (power1.out) starts at full speed; a tween with no ease should start and stop at rest.
assets.set("gsap.min.js", `${await readFile(gsap, "utf8")}\n;gsap.defaults({ease: "power1.inOut"});\n`);
assets.set("reel-motion.js", await readFile(new URL("./reel_motion.js", import.meta.url), "utf8"));
for (const scene of master?.scenes ?? []) {
    if (scene.clip) continue;
    for (const supplied of ["gsap.min.js", "reel-motion.js"]) {
        assets.set(`scene-${scene.number}/${supplied}`, assets.get(supplied));
    }
}
// Decode approved Manim frames before capture; a Chrome video seek can paint the preceding frame.
async function* pngFrames(stream) {
    let bytes = Buffer.alloc(0);
    let offset = 8;
    for await (const chunk of stream) {
        bytes = Buffer.concat([bytes, chunk]);
        while (offset + 12 <= bytes.length) {
            const end = offset + 12 + bytes.readUInt32BE(offset);
            if (end > bytes.length) break;
            const lastChunk = bytes.toString("ascii", offset + 4, offset + 8) === "IEND";
            offset = end;
            if (lastChunk) {
                yield bytes.subarray(0, end);
                bytes = bytes.subarray(end);
                offset = 8;
            }
        }
    }
    if (bytes.length) throw new Error("Incomplete Manim frame from FFmpeg.");
}

const decoders = new Map();
async function manimFrame(scene, local) {
    let decoder = decoders.get(scene.number);
    if (!decoder) {
        const nextCut = master.scenes[scene.number]?.cut ?? count;
        const last = stillFrame === null ? Math.max(0, Math.min(scene.frames - 1, nextCut - 1 - scene.first)) : local;
        const decoderProcess = spawn(ffmpeg, [
            "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-f", "mov", "-i",
            join(contextHome, `scene-${scene.number}.mp4`),
            "-vf", `select=gte(n\\,${local})`, "-fps_mode", "passthrough",
            "-map", "0:v:0", "-frames:v", String(last - local + 1), "-threads", "1",
            "-c:v", "png", "-f", "image2pipe", "-",
        ], { stdio: ["ignore", "pipe", "inherit"] });
        const exit = once(decoderProcess, "exit");
        exit.catch(() => {});
        decoder = { process: decoderProcess, exit, images: pngFrames(decoderProcess.stdout), last: local - 1 };
        decoders.set(scene.number, decoder);
    }
    if (decoder.last === local) return null;
    let picture;
    while (decoder.last < local) {
        const { value, done } = await decoder.images.next();
        if (done) {
            await decoder.exit;
            throw new Error(`Manim scene ${scene.number} is missing frame ${local}.`);
        }
        picture = value;
        decoder.last++;
    }
    return `data:image/png;base64,${picture.toString("base64")}`;
}

const contextHome = process.env.HOME;
const context = await chromium.launchPersistentContext(contextHome, {
    executablePath: chrome, headless: true, chromiumSandbox: true,
    viewport: { width: 720, height: 1280 }, serviceWorkers: "block",
    args: [
        "--disable-background-networking", "--disable-extensions",
        "--host-resolver-rules=MAP * ~NOTFOUND",
        "--proxy-server=http://127.0.0.1:1", "--proxy-bypass-list=<-loopback>",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ],
});
let encoder;
try {
    const page = context.pages()[0];
    let scriptError;
    page.on("pageerror", error => { scriptError ??= error; });
    await context.route("**/*", async route => {
        const request = route.request();
        const url = new URL(request.url());
        const name = url.pathname.slice(1);
        if (url.origin !== origin || request.method() !== "GET") {
            await route.abort();
            return;
        }
        if (!assets.has(name)) {
            await route.abort();
            return;
        }
        await route.fulfill({
            status: 200,
            contentType: mime[name.split(".").at(-1)],
            headers: { "Content-Security-Policy": csp, "X-Content-Type-Options": "nosniff" },
            body: assets.get(name),
        });
    });
    if (master) {
        await page.addInitScript(cues => {
            Object.defineProperty(window, "reelCue", {
                value(number) {
                    if (!Number.isInteger(number) || number < 0 || number >= cues.length) {
                        throw new Error("Use a supplied phrase cue number.");
                    }
                    return cues[number] / 30;
                },
            });
        }, master.cue_frames);
    }
    await page.goto(`${origin}/index.html`, { waitUntil: "load" });
    if (scriptError) throw scriptError;
    const seek = await page.evaluateHandle(async scenes => {
        function findTimeline(win, id) {
            const root = win.document.querySelector(`[data-composition-id="${id}"]`);
            const timeline = win.__timelines?.[id];
            if (!root || root.dataset.width !== "720" || root.dataset.height !== "1280" ||
                !timeline || typeof timeline.totalTime !== "function") {
                throw new Error(`Expected a 720x1280 ${id} composition and window.__timelines.${id} GSAP timeline.`);
            }
            timeline.pause();
            return [root, timeline];
        }
        const [root, timeline] = findTimeline(window, scenes ? "reel" : "shot");
        if (!scenes) return frame => { timeline.totalTime(frame / 30, true); };

        const slots = [...root.querySelectorAll("[data-reel-scene]")];
        if (slots.length !== scenes.length || slots.some((slot, i) =>
            slot.tagName !== "DIV" || Number(slot.dataset.reelScene) !== scenes[i].number ||
            Number(slot.dataset.startCue) !== scenes[i].cue || slot.querySelector("[data-reel-scene]"))) {
            throw new Error("The master composition must contain the authored scene slots in order.");
        }
        function until(node, type) {
            return new Promise((resolve, reject) => {
                const controller = new AbortController();
                const done = error => {
                    clearTimeout(timer);
                    controller.abort();
                    if (error) reject(new Error(`Scene media failed while waiting for ${type}.`));
                    else resolve();
                };
                const timer = setTimeout(() => done(true), 5000);
                const options = { once: true, signal: controller.signal };
                node.addEventListener(type, () => done(false), options);
                node.addEventListener("error", () => done(true), options);
            });
        }
        const players = await Promise.all(scenes.map(async (scene, index) => {
            const slot = slots[index];
            const node = document.createElement(scene.clip ? "img" : "iframe");
            node.style.cssText = "display:block;width:720px;height:1280px;border:0;pointer-events:none";
            if (!scene.clip) {
                const ready = until(node, "load");
                node.src = `scene-${scene.number}/index.html`;
                slot.append(node);
                await ready;
            } else {
                slot.append(node);
            }
            const childTimeline = scene.clip ? null : findTimeline(node.contentWindow, "shot")[1];
            const display = [slot.style.getPropertyValue("display"), slot.style.getPropertyPriority("display")];
            slot.style.setProperty("display", "none", "important");
            return { scene, slot, node, childTimeline, display };
        }));
        let active;
        return async (frame, picture) => {
            const next = players.findLast(player => player.scene.cut <= frame);
            if (active !== next) {
                active?.slot.style.setProperty("display", "none", "important");
                next.slot.style.setProperty("display", ...next.display);
                active = next;
            }
            const { scene, node, childTimeline } = active;
            const local = Math.min(scene.frames - 1, Math.max(0, frame - scene.first));
            timeline.totalTime(frame / 30, true);
            if (childTimeline) {
                childTimeline.totalTime(local / 30, true);
            } else if (picture) {
                node.src = picture;
                await node.decode();
            }
        };
    }, master?.scenes ?? null);
    const capture = async frame => {
        const scene = master?.scenes.findLast(scene => scene.cut <= frame);
        const picture = scene?.clip
            ? await manimFrame(scene, Math.min(scene.frames - 1, Math.max(0, frame - scene.first)))
            : null;
        await page.evaluate(([apply, number, image]) => apply(number, image), [seek, frame, picture]);
        const png = await page.screenshot({ type: "png" });
        if (scriptError) throw scriptError;
        return png;
    };
    if (stillFrame !== null) {
        await pipeline(Readable.from([await capture(stillFrame)]), process.stdout);
    } else {
        const output = join(process.env.HOME, "preview.mp4");
        encoder = spawn(ffmpeg, [
            "-v", "error", "-f", "image2pipe", "-framerate", "30", "-c:v", "png", "-i", "-",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-fs", "134217728", output,
        ], { stdio: ["pipe", "ignore", "inherit"] });
        const exit = once(encoder, "exit");
        const inputClosed = finished(encoder.stdin);
        inputClosed.catch(() => {});
        for (let frame = 0; frame < count; frame++) {
            const png = await capture(frame);
            if (!encoder.stdin.write(png)) await once(encoder.stdin, "drain");
        }
        encoder.stdin.end();
        await inputClosed;
        const [code] = await exit;
        if (code !== 0) throw new Error(`FFmpeg preview encoder exited with ${code}.`);
        await pipeline(createReadStream(output), process.stdout);
    }
} finally {
    if (encoder?.exitCode === null) encoder.kill();
    for (const { process } of decoders.values()) {
        process.stdout.destroy();
        if (process.exitCode === null && process.signalCode === null) process.kill();
    }
    await context.close();
}
