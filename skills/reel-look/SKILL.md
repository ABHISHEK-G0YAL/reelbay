---
name: reel-look
description: Step 03 of reelbay and human gate 2. The look was picked at setup (one of 55 looks or a Custom look; if not, the user picks it here); the agent draws a proof still of the book's own first hook in that look, compares it with the reference, has a fresh reviewer check it, and the user approves the look in the desk. Use after the first script is approved, or when the user wants a different look.
argument-hint: "[project-dir]"
---

> **Paths.** `${CLAUDE_SKILL_DIR}` is the folder holding this SKILL.md (Claude Code fills it in; in other
> agents, use that folder's absolute path). Shared tools live in the sibling `reelbay` skill:
> `${CLAUDE_SKILL_DIR}/../reelbay/`. Below, `reelkit` means
> `python3 "${CLAUDE_SKILL_DIR}/../reelbay/scripts/reelkit.py"` and `<reelbay>` that folder.

# 03 · Lock the look (gate 2)

The look is fixed for the whole book: every shot, the master edit and every reel. Prove it on one still
before anything moves.

1. **The look is usually picked already**, at setup (`style.json` exists): skip to step 3. If not, offer
   the looks. Open the desk at `http://127.0.0.1:4880/#style` (start it if needed): 55 cards with
   reference stills (hover plays the motion preview where there is one) and a Custom field. Or list them in
   chat with `reelkit styles`. The user picks; read `look/choice.json` or their chat answer. Never choose
   for them. For Custom, ask for the written direction and up to two reference stills (their own images).
2. **Lock it:**
   ```bash
   reelkit look <project> <id>          # or: reelkit look <project> --custom "<their words>" --ref a.png --ref b.png
   ```
   Read the craft skills listed in `style.json` → `craft_skills` (always `craft-styles` or
   `craft-anidoodle`, plus `craft-vox` / `craft-manim` for those families, plus `craft-look-proof`).
3. **Draw the proof.** Take the first reel's Hook visual and its opening source claim. In
   `<project>/look/proof-1/`, write an original `index.html` shot (HyperFrames SVG; see `craft-hyperframes`)
   that shows that hook in the locked look at its most demanding moment. Keep the caption lane (bottom
   ~240 px) clear. Then:
   ```bash
   reelkit still <project>/look/proof-1 --frame 45 --compare <first reference in style.json>
   cp <project>/look/proof-1/stills/compare-0045.png <project>/look/proof-1.png
   ```
   Read the compare image yourself first (`craft-look-proof` step 2) and fix what is off.
4. **Fresh review**, mode `still` on `look/proof-1` (writes `look/review.json`); at most two rounds.
   Optionally make a second proof (`proof-2`) of a different kind of shot, e.g. a diagram, if the book
   needs both.
5. **Gate 2.** Point the user to the desk's Style panel (proof stills appear there) and say in one or two lines
   how the look is applied (palette, marks, type, staging) and anything the reviewer left open. If they leave
   notes (`look/feedback.json`), revise the proof and show it again. If they pick another look, start over
   at 2. When they approve (desk sets `gates.look`; or `reelkit approve <project> look` after they say so
   in chat), go to `reel-voice` for the first reel.
