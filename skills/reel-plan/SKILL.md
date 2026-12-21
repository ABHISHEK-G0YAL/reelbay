---
name: reel-plan
description: Step 02 of reelbay and human gate 1, once per chapter. Turns the current chapter (never the whole book) into reels of 25–80 seconds, writes a source-grounded narration script for each (phrases that double as captions and cut points, plus hook/change/result visual beats), has a fresh reviewer check them against the book, then opens the desk so the user edits and approves the plan and scripts. Use after setup, or when the user changes topics or scripts.
argument-hint: "[project-dir]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 02 · Plan the reels and write the scripts (gate 1)

Everything downstream is timed to these words, so they get the user's approval before any voice or art.

**One chapter at a time.** Plan only the current chapter (`state.json` → `chapter`; set it with
`reelkit chapter <project> <id>`). Its sections and subsections are source text, not separate choices: cover
the chapter in source order. The next chapter is planned only after every reel of this one is approved.

## 1. Estimate the chapter
Read every passage of the current chapter (and its sections, if it has any) in `book/topics.json`. Silently draft one working voiceover
with no length limit: every distinct idea once, conditions and exceptions kept, filler and repetition gone;
for a story, every consequential event in order. Estimate its length at **150 words per minute**.

## 2. Divide the chapter into reels
- A chapter becomes one reel if its essentials fit in 80 s, otherwise a few reels (usually 2–4), each
  25–80 s and each ending on a payoff or a natural hand-off. Name reel ids after the chapter:
  `<chapter id>-<n>-<slug>`, e.g. `ch01-1-the-dursleys`, and give every reel `"chapter": "<chapter id>"`.
- Teach a whole topic or subtopic in one reel by default, **25–80 s**. Cover the essential ideas or story
  beats, not every detail. Never stretch a thin idea with filler.
- Respect the author's topic boundaries. A short topic (under ~25 s) may merge with the **next** selected
  topic only if together they make one coherent idea or story beat and stay within 80 s.
- Split an overlong topic only at a meaningful boundary (a new idea; for fiction, a scene change, speaker or
  setting change, decision, reversal or consequence), into parts that each hold 25–80 s and each end on a
  payoff or a natural hand-off. Never split and merge the same topic. Keep a claim or demonstration together
  with the source conditions that change its outcome.
- Keep source order and chronology. Give each reel an `objective` (what the viewer learns, or the story beat)
  and a one-line `why` for the grouping.

## 3. Write each script
Write original, plain, spoken English for a short video (the voice is a British English narrator).
- Length: `target_seconds` × 150 / 60 words. Split into natural phrases of roughly **6–10 words (2–3 s)**,
  each at most 165 characters, 1–32 phrases. Each phrase is a caption and a possible picture cut: end a
  phrase where the picture should change.
- Open on a specific everyday moment, a surprising observation, or a visual question the reel answers. No
  greetings, no "in this chapter", no page or document talk.
- Direct and concrete: actions and a payoff. Explain the mechanism and the takeaway; use an example only if
  the passage gives it.
- **Every factual detail must be in the assigned passages.** No background mechanisms, named agents,
  outcomes or causal claims from memory. If the passage is short, clarify what it says. Commit to one
  demonstration from hook to payoff; do not mix experiments or add effects the source does not support.
- When a change in setup or assumption changes the outcome, say what changes and what happens in each case.
  Never turn a conditional observation into a general rule. Cut filler before cutting that detail.
- For a story: events and consequences in order, end on this part's turning point, no spoilers.
- Add exactly three `visuals`: **Hook** (a recognisable subject or question on screen at once),
  **Change** (the visible causal change), **Result** (the settled picture that proves the point). Name what
  the viewer sees and what stays consistent. Possible with SVG/GSAP drawing or Manim diagrams; no literal
  footage, talking heads or PDF pages.
Read `craft-editorial` once before writing visuals.

Write `<project>/plan.json` (format: `<reelbay>/reference/formats.md`) for this chapter only, with
`"chapter": "<chapter id>"` at the top and on every reel, including each reel's `source` passages.

## 4. Fresh review of the scripts
Ask the reviewer (`reel-reviewer` in Claude Code; elsewhere a fresh subagent briefed with
`<reelbay>/reference/reviewer.md`) for mode `script`, round 1. Fix every material issue in `plan.json`;
if any reel was `fix`, run round 2. Issues left after round 2 go into that reel's `notes` for the user.

## 5. Gate 1: the user approves
Start the desk (`python3 <reelbay>/desk/server.py <project>`, in the background) and open
`http://127.0.0.1:4880/#plan` for the user. Summarise in chat: the chapter, number of reels, each title, target length,
what part of the chapter each covers, and anything the reviewer left open. The user can edit phrases, untick reels, leave notes,
or approve. When they say they are done, re-read `plan.json`: apply their notes (rewrite, re-review if you
changed facts) and come back. When they approve (the desk sets `gates.plan`; or record their chat approval
with `reelkit approve <project> plan`):
```bash
# for each reel with include != false
mkdir -p <project>/reels/<id> && <write that reel object to> <project>/reels/<id>/script.json
```
Then go to `reel-look` (first chapter only; the look stays locked for later chapters) or straight to
`reel-voice`.
