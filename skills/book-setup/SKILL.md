---
name: book-setup
description: Step 01 of reelbay. Checks the toolchain (Python, FFmpeg, Node, Chrome, GSAP, Playwright, Qwen voice, optional Manim), creates the reels project and turns the PDF into a topic tree with passages. Use when starting reels from a new PDF or when reelkit reports something missing.
argument-hint: "<book.pdf> [project-dir]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 01 · Setup: tools, project, topics

1. **Make sure the machine is ready.** If `~/.reelbay/setup.json` is missing, run the `reelbay-setup`
   skill first (check, reuse or install with yes/no questions, self test). Otherwise a quick
   `python3 "<reelbay>/scripts/setup.py" check` is enough; offer `reelbay-setup` if a part this book needs
   is missing. Without the voice part you can still plan, pick the look and draw shots, but not narrate or
   assemble.
2. **Create the project** (default `reels-project/`):
   ```bash
   reelkit init <project>
   ```
3. **Read the book's structure**, the way document-reels does (structure headings, then bookmarks, then the
   printed contents, then numbered headings, then heading sizes):
   ```bash
   python3 "<reelbay>/scripts/book_tree.py" read <book.pdf> <project>/book
   ```
   It keeps `original.pdf` and writes `tree.json` and `topics.json` (chapters with page anchors and their
   source passages), then lists the outline. The output folder must not exist yet. Entries marked
   `may_discard` are front matter or bookmarks with no body text (a cover, a contents or copyright entry, a
   bookmark that is only the book's title). As the service's outline review does, discard only obvious
   non-study entries among those, keep real chapters, prefaces with content and anything ambiguous:
   ```bash
   python3 "<reelbay>/scripts/book_tree.py" drop <project>/book <n> [<n>…]
   ```
   If no headings are found at all, run `reelkit pdftext <book.pdf> <project>/book-pages.json` and build
   `topics.json` yourself from headings you can see in the text (chapters with `id`, `number`, `title`,
   `page_index`, `source: [{page_index, text}]`, `children`). A scan with no text needs OCR first: tell the user.
4. **Pick the visual style now, before any planning**, as document-reels asks for it with the PDF. Start the
   desk in the background if it is not running and open `http://127.0.0.1:4880/` for the user:
   ```bash
   python3 "<reelbay>/desk/server.py" <project> --port 4880
   ```
   It opens on the style grid (every look with its reference still; hover plays the motion preview; a
   collection filter; a Custom box). Say in one line: pick one look for the whole book, press "Use this
   style", then tell me in chat. Or list them with `reelkit styles` and let the user name one. Never pick for
   them. Then lock it:
   ```bash
   reelkit look <project> <id>          # or: reelkit look <project> --custom "<their words>" --ref a.png
   ```
   (Read `look/choice.json` for the id or the custom words.) The proof still in that look comes later, in
   `reel-look`, once the first reel's hook exists.
5. **Show the chapters and start with chapter 1.** reelbay always works **chapter by chapter**: the
   unit is the book's top-level chapter, never a topic or subtopic (those are only source text inside the
   chapter). Show the chapter list (number, title, first page, rough word count) in a short table. Do not ask
   which chapters to make. Ask one yes/no question (AskUserQuestion where available): "Start with chapter 1,
   <title>?" On yes:
   ```bash
   reelkit chapter <project> <first chapter id>
   ```
   then go to `reel-plan` for that chapter only. On no, ask which chapter to start from instead, and start
   that one the same way. Never plan or make more than one chapter at a time.
