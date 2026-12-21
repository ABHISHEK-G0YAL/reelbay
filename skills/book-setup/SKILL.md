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
3. **Read the book's structure.**
   ```bash
   python3 "<reelbay>/scripts/pdf_topics.py" <book.pdf> <project>/book
   ```
   This keeps `original.pdf`, writes `topics.json` (chapters → topics → passages with page numbers) and
   `interactive.pdf` (each heading links to its topic). The output folder must not exist yet.
   If it reports *no bookmarks or numbered headings*, run
   `reelkit pdftext <book.pdf> <project>/book-pages.json` and build the topic list yourself from headings you
   can see in the text (write it to `<project>/book/topics.json` in the same shape: chapters with
   `id`, `number`, `title`, `page_index`, `source: [{page_index, text}]`, `children`). A scan
   with no text needs OCR first: tell the user.
4. **Show the chapters and start with chapter 1.** reelbay always works **chapter by chapter**: the
   unit is the book's top-level chapter, never a topic or subtopic (those are only source text inside the
   chapter). Show the chapter list (number, title, first page, rough word count) in a short table. Do not ask
   which chapters to make. Ask one yes/no question (AskUserQuestion where available): "Start with chapter 1,
   <title>?" On yes:
   ```bash
   reelkit chapter <project> <first chapter id>
   ```
   then go to `reel-plan` for that chapter only. On no, ask which chapter to start from instead, and start
   that one the same way. Never plan or make more than one chapter at a time.
