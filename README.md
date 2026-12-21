# reelbay

Turn a PDF book or document into short vertical explainer reels with your coding agent.
The agent writes, directs, animates and edits; `reelkit` renders, measures and checks; a fresh reviewer
inspects every still and every motion; and you approve at three gates in a local review desk.

Output per reel: `final.mp4`, 720×1280, 30 fps, H.264 + AAC, with a selectable English caption track, a
British English Qwen3 narration, and animation timed to the spoken words.

It is the agent-native version of the `document-reels` service: the same PDF topic reader, Qwen narration
and alignment, Chrome/GSAP and sandboxed Manim renderers, delivery checker, 55 looks and craft guidance,
without the service, its queues or an OpenAI/Ollama model.

## The flow

```
01 setup ─► 02 plan + scripts ─► 03 look ─► 04 voice ─► 05 scenes ─► 06 shots ─► 07 assemble
             GATE 1               GATE 2                            reviewer:        GATE 3
             you approve          you approve                        still, motion   you approve
             plan and scripts     the look + proof                                   each reel
```

| Step | Skill | What happens | Who decides |
|---|---|---|---|
| 01 | `book-setup` | Checks the toolchain, creates the project, reads the PDF's chapter tree bookmarks-first (`book_tree.py`, as document-reels) | — |
| 02 | `reel-plan` | The document-reels planner, one chapter and one batch at a time: times a working narration per topic, keeps, merges or splits topics into 25–80 s reels by block range, writes grounded scripts (phrases = captions = cut points) with hook/change/result beats; reviewer checks them against the book | **You**, in the desk's Plan tab |
| 03 | `reel-look` | You pick 1 of 55 looks (or Custom); the agent draws a proof still of your book's first hook beside the reference; reviewer checks it | **You**, in the Look tab |
| 04 | `reel-voice` | One Qwen3 take, whole-take tempo, forced alignment of every phrase and word | — |
| 05 | `reel-scenes` | Shots on measured cues, a beat every 1.5–3 s on the words that name it; `reelkit timing` enforces it | — |
| 06 | `reel-shots` | Per shot: still → compare → **reviewer** → choreography → animate → motion audit → **reviewer** (max two rounds each) | Reviewer |
| 07 | `reel-assemble` | Master edit on the narration clock, final MP4 muxed and verified, **reviewer** on the whole reel | **You**, in the Reels tab (timestamped comments) |

Run the master skill and it picks the next step from `state.json`: `/reelbay:reelbay` in Claude Code, or ask
"make reels from book.pdf with reelbay" / "continue my reels".

The review desk (`python3 skills/reelbay/desk/server.py <project>`, http://127.0.0.1:4880) opens on
**Overview**, a read-only tracker of everything done so far: the book PDF beside its chapter tree, each
chapter's planning batches (topics, block ranges, pages, working-narration timings), and every reel's nine
stages (script, review, plan ok, voice, scenes, shots, master, final, approved) with the evidence behind
them: the script and the reviewer's issues, the narration with captions, each shot's verdicts and stills,
the verified final video. Click a reel or a page tag to turn the PDF to its pages. An activity feed lists
the files changed most recently and refreshes every few seconds. Overview starts and stops nothing; you
steer the work in chat. The other three tabs are one per
gate: edit script phrases and leave notes; pick a look from the gallery and judge the proof; play a reel
with captions, press **C** to comment at a moment, approve or ask for changes. It writes files only; tell
the agent "done" or "approved" in chat.

## Install

Private repo: each machine needs Git access (`gh auth login && gh auth setup-git`, or an SSH key).

| Agent | Install | Invoke |
|---|---|---|
| **Claude Code** | `claude plugin marketplace add ABHISHEK-G0YAL/reelbay`<br>`claude plugin install reelbay@reelbay` | `/reelbay:reelbay` |
| **Codex** (CLI / app) | `codex plugin marketplace add ABHISHEK-G0YAL/reelbay`<br>then install **Reelbay** from `/plugins` or the Plugins tab | `$reelbay` or ask |
| **GitHub Copilot CLI** | `copilot plugin marketplace add ABHISHEK-G0YAL/reelbay`<br>`copilot plugin install reelbay@reelbay` | `/reelbay` or ask |
| **Antigravity** | `agy plugin install https://github.com/ABHISHEK-G0YAL/reelbay.git`<br>if the private clone fails: `git clone git@github.com:ABHISHEK-G0YAL/reelbay.git && agy plugin install ./reelbay` | `/reelbay:reelbay` |
| **Gemini CLI** | `gemini skills install https://github.com/ABHISHEK-G0YAL/reelbay.git --path skills` | ask |
| **VS Code Copilot / Cursor / others** | `npx skills add ABHISHEK-G0YAL/reelbay`, or copy `skills/*` into `.github/skills/`, `.agents/skills/` or `~/.agents/skills/` | ask |

Try it without installing: `claude --plugin-dir ./reelbay` · `copilot --plugin-dir ./reelbay`.

**Keep the skills together.** Step and craft skills use the tools inside the `reelbay` skill folder
(`../reelbay/` next to them). Plugin installs keep that layout; if you copy by hand, copy all 17 folders.
The `reel-reviewer` agent is for Claude Code (and Antigravity); other agents start a fresh subagent with
`skills/reelbay/reference/reviewer.md` as its brief.

### Chapter by chapter

reelbay works through a book one chapter at a time, by its top-level chapters (never topics or subtopics).
After setup it asks one question, "Start with chapter 1?", plans and makes only that chapter's reels, and
asks about the next chapter only once you have approved every reel of the current one. You pick the look once.

### First run

The first time you start Claude Code after installing, reelbay asks one question: set this computer up now?
Say yes and the agent runs `reelbay-setup`: it checks every tool each step needs, offers to reuse environments
you already have, installs the rest after one yes/no (into `~/.reelbay/`, no sudo), and runs a real self test.
Other agents do the same the first time you run the `reelbay` skill. Any time later: `/reelbay:reelbay-setup`, or
`python3 skills/reelbay/scripts/setup.py check`.

## Toolchain

Step 01 runs `reelkit doctor` and asks before installing anything.

| Need | For | Install |
|---|---|---|
| Python 3.10+, FFmpeg/ffprobe | everything | your package manager |
| pypdf, pypdfium2, pydantic, Pillow, NumPy | topics, stills, sheets, checks | `pip install -r skills/reelbay/requirements.txt` |
| mlx-audio (Apple silicon) | Qwen3 voice + aligner (~2 GB of models, downloaded once) | `pip install -r skills/reelbay/requirements-audio.txt` |
| Node 22+, Chrome/Chromium, `gsap`, `playwright-core` | HyperFrames/GSAP shots and the master edit | `cd skills/reelbay/renderer && npm install` (or `REELBAY_NODE_MODULES=…`; `REELBAY_CHROME=…`) |
| Manim Community (macOS) | optional Manim shots, run in a `sandbox-exec` worker with no network or outside reads | `pip install -r skills/reelbay/requirements-manim.txt` |

## Layout

```
skills/
  reelbay/            master skill + shared tools
    scripts/          reelkit.py, pdf_topics.py, narrate.py, verify_media.py, manim_worker.py, …
    renderer/         render_native.mjs (headless Chrome capture), reel_motion.js, package.json
    desk/             review desk (server.py + ui/)
    styles/           catalog (23 looks, stills, motion previews, 4 starters), anidoodle (32 looks), Manim example
    reference/        formats.md, tools.md, reviewer.md
  book-setup, reel-plan, reel-look, reel-voice, reel-scenes, reel-shots, reel-assemble     (steps)
  craft-editorial, craft-look-proof, craft-liveliness, craft-hyperframes, craft-manim,
  craft-master, craft-styles, craft-vox, craft-anidoodle                                  (craft)
agents/reel-reviewer.md
```

Third-party material: see `NOTICE.md`.
