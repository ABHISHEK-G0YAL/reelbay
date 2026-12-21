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

1. **Check the machine.**
   ```bash
   reelkit doctor
   ```
   Each step needs its own row: topics (pypdf, pypdfium2), narration (mlx-audio on Apple silicon; the Qwen
   voice and aligner download once from Hugging Face, ~2 GB), shots and master (Node 22+, Chrome or
   Chromium, `gsap`, `playwright-core`, numpy, Pillow), Manim shots (optional, macOS).
   Show the user what is missing and the install commands `doctor` prints. **Ask before installing.**
   - Python: `python3 -m pip install -r <reelbay>/requirements.txt` (+ `requirements-audio.txt`,
     `requirements-manim.txt`). Prefer a virtual environment, and run every reelbay script with it.
   - Renderer: `cd <reelbay>/renderer && npm install`, or set `REELBAY_NODE_MODULES` to an existing
     `node_modules` that has `gsap` (or `hyperframes`) and `playwright-core`.
   - Chrome elsewhere: `REELBAY_CHROME=/path/to/chrome`.
   Without the voice stack you can still plan, pick the look and draw shots, but not narrate or assemble.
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
4. **Show the tree** to the user: chapter and topic titles with page numbers, a count of passages and a rough
   word count per topic. Ask which chapters or topics to turn into reels (default: all of them, in order).
   Then go to `reel-plan`.
