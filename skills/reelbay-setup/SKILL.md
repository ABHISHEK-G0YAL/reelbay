---
name: reelbay-setup
description: Sets up this computer for reelbay - checks every tool and package each step needs, shows what is ready and what is missing, reuses environments that already have them, installs the rest after one yes/no question, and runs a real self test. Use the first time reelbay is installed or run, when a reelbay step reports a missing tool, or when the user says "set up reelbay", "check reelbay" or "what does reelbay need".
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). The setup tool is
> `${CLAUDE_SKILL_DIR}/../reelbay/scripts/setup.py`; below, `setup` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/setup.py"`.

# Set up reelbay on this computer

Do the work yourself; the user only answers yes/no. Ask with AskUserQuestion when you have it (options
"Yes (Recommended)" / "No"); otherwise ask one short yes/no line in chat and wait. Never use sudo. Never
install anything they said no to.

1. **Check.**
   ```bash
   setup check
   ```
   Parts: `core` (Python packages, ffmpeg: every step), `voice` (Qwen narration, Apple silicon), `renderer` (Node, Chrome, gsap, playwright-core: shots and the master edit), `manim` (optional Manim shots, macOS). Summarise in a few lines: what is ready, what is missing, and the size of each missing
   part (the `to install` lines give sizes and whether Homebrew is needed).
2. **Reuse first.** If the check lists environments already on this computer that have what reelbay needs
   ("Already on this computer" / "already have"), ask: "Use <path> (it already has <what>) instead of
   installing a new copy?" On yes: `setup reuse <path> [<path>…]`, then `setup check` again.
3. **Install what is still missing, in one question.** List the required missing parts with their sizes and
   ask "Install these now?" On yes:
   ```bash
   setup install all-missing
   ```
   It creates a private Python environment under `~/.reelbay/venv` (the scripts switch to it on their own),
   installs packages there, and uses Homebrew only for ffmpeg or node if those are missing. Large downloads
   can take minutes: run it in the background and tell the user what is downloading. If a part fails, show
   the error line and the fix it suggests, and ask before trying that fix.
4. **Optional parts**, one yes/no each, only if missing: `manim`: "Also install Manim for math and graph shots (~150 MB, optional)?" → `setup install manim`. A missing Chrome cannot be installed from here: ask the user to install Google Chrome, or to give you a Chromium path for `REELBAY_CHROME`.
5. **Prove it works.**
   ```bash
   setup selftest
   ```
   Report each line. A failure here means a part is not really usable; fix it (with a yes/no where it
   installs something) and run the selftest again.
6. **Record it**, so nobody is asked again: `setup done`. If the user declined setup altogether:
   `setup decline` and tell them they can run this skill any time. Then go back to whatever they asked for.
