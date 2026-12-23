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
| 01 | `book-setup` | Checks the toolchain, creates the project, reads the PDF's chapter tree bookmarks-first (`book_tree.py`, as document-reels), then you pick the visual style (1 of 55 looks, or Custom) before anything is planned, as document-reels asks with the PDF | **You**, in the studio's style grid |
| 02 | `reel-plan` | The document-reels planner, one chapter and one batch at a time: times a working narration per topic, keeps, merges or splits topics into 25–80 s reels by block range, writes grounded scripts (phrases = captions = cut points) with hook/change/result beats; reviewer checks them against the book | **You**, in each reel's Script step |
| 03 | `reel-look` | The agent draws a proof still of your book's first hook in the chosen look, beside the reference; reviewer checks it | **You**, in the style sheet |
| 04 | `reel-voice` | One Qwen3 take, whole-take tempo, forced alignment of every phrase and word | — |
| 05 | `reel-scenes` | Shots on measured cues, a beat every 1.5–3 s on the words that name it; `reelkit timing` enforces it | — |
| 06 | `reel-shots` | Per shot: still → compare → **reviewer** → choreography → animate → motion audit → **reviewer** (max two rounds each) | Reviewer |
| 07 | `reel-assemble` | Master edit on the narration clock, final MP4 muxed and verified, **reviewer** on the whole reel | **You**, in each reel's Final step (timestamped comments) |

Run the master skill and it picks the next step from `state.json`: `/reelbay:reelbay` in Claude Code, or ask
"make reels from book.pdf with reelbay" / "continue my reels".

The studio (`python3 skills/reelbay/desk/server.py <project>`, http://127.0.0.1:4880) is one local page
laid out like the document-reels UI, with more in it:
- **Style grid first**: every look with its reference still, a motion preview on hover, collection filters
  and a Custom box. The proof still of your look appears in the same sheet later.
- **Book on the left**: the PDF; every page tag in the tree turns it to that page.
- **Chapters and reels on the right**: progress counts, a "Finished reels" shelf, each chapter with its
  planning table (batches, topics, block ranges, pages, timed working narration, reels made from each) and
  one card per reel. A card's stage arrows (Script, Review, Voice, Scenes, Shots, Edit, Final) each open
  that stage: the editable script before you approve the plan, the reviewer's issues, the narration with a
  caption that follows the audio, the scene table, shot stills with their verdicts, the master edit, and the
  final video with comments at a moment (press **C**) and Approve.
- **A "what needs you" bar** that names the one thing waiting for you, or says nothing does.

It refreshes every few seconds while the agent works. It only writes your choices and approvals to files;
it starts and stops nothing. Steer the work in chat and tell the agent "done" or "approved" there.

## Install

The repo is public, so installing needs no GitHub sign-in.

| Agent | Install | Invoke |
|---|---|---|
| **Claude Code** | `claude plugin marketplace add ABHISHEK-G0YAL/reelbay`<br>`claude plugin install reelbay@reelbay` | `/reelbay:reelbay` |
| **Codex** (CLI / app) | `codex plugin marketplace add ABHISHEK-G0YAL/reelbay`<br>then install **Reelbay** from `/plugins` or the Plugins tab | `$reelbay` or ask |
| **GitHub Copilot CLI** | `copilot plugin marketplace add ABHISHEK-G0YAL/reelbay`<br>`copilot plugin install reelbay@reelbay` | `/reelbay` or ask |
| **Antigravity** | `agy plugin install https://github.com/ABHISHEK-G0YAL/reelbay.git`<br>or from a local clone: `git clone https://github.com/ABHISHEK-G0YAL/reelbay.git && agy plugin install ./reelbay` | `/reelbay:reelbay` |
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

## Credits

- The 32 Anidoodle looks and their preview plates are by Alex Greenshpun
  ([Anidoodle](https://github.com/alexgreensh/anidoodle), Apache-2.0).
- The craft guidance learned from Animate, Huashu Art Motion, Lemo Opuscar, Vox Director, Brag, rea-video,
  3Blue1Brown's ManimGL and Manim Community.
- Rendering and voice rely on HyperFrames, GSAP, Playwright, Manim Community and Qwen3.

Authors, links and licences are in [NOTICE.md](NOTICE.md).

## License

[MIT](LICENSE) © 2026 Abhishek Goyal, except the Anidoodle material in `skills/reelbay/styles/anidoodle/` and
`skills/craft-anidoodle/`, which is under [Apache-2.0](skills/reelbay/styles/anidoodle/LICENSE). See [NOTICE.md](NOTICE.md).
