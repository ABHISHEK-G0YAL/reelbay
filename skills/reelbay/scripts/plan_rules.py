"""Planning rules ported from document-reels (plan_topics.py, document_feed.py, repair_pdf.py).

The service asks a model for each judgement; in reelbay the agent makes the judgement and these functions
apply the same deterministic rules: source blocks, topic groups, planning batches, narration timing, the
merge/split layout check, target lengths and the script check. Keep them in step with the service.
"""

from __future__ import annotations

import re

EFFECTIVE_WPM = 150  # Includes ordinary pauses for emphasis and transitions.
MERGE_BELOW_SECONDS = 25
SPLIT_ABOVE_SECONDS = 80
EPISODE_SECONDS = (25, 80)
MAX_REELS_PER_PLAN = 16
PLAN_BATCH_TOPICS = 4
PLAN_BATCH_CHARS = 40_000
TOPIC_BLOCKS = 24
TOPIC_CHARS = 12_000
MAX_BATCH_BLOCKS = 100
MAX_PHRASES = 30
MAX_PHRASE_CHARS = 165
FRONT_MATTER = re.compile(
    r"^(?:front cover|front leaf|(?:table of )?contents|copyright|all rights reserved|"
    r"(?:first|second|third|revised|\d+(?:st|nd|rd|th)) edition)$", re.I,
)
DOCUMENT_TALK = re.compile(r"\b(?:pages?|chapters?|sections?)\s+(?:\d|[IVX]+\b)|"
                           r"\b(?:this|the|our) (?:pdf|textbook|chapter|page)\b", re.IGNORECASE)


def spoken_seconds(text: str) -> float:
    return len(text.split()) * 60 / EFFECTIVE_WPM


def max_episodes(seconds: float) -> int:
    return max(2, int(seconds // EPISODE_SECONDS[0])) if seconds > SPLIT_ABOVE_SECONDS else 1


def ordered_passages(page_index: int, text: str):
    """Blocks of at most ~145 words, cut at a sentence end where possible (plan_topics.ordered_passages)."""
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        words = paragraph.split()
        while words:
            end = len(words)
            if end > 145:
                end = next((i for i in range(145, 75, -1)
                            if words[i - 1].rstrip("\"'”’").endswith((".", "!", "?"))), 145)
            yield page_index, " ".join(words[:end])
            words = words[end:]


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get("children", []))


def chapter_batches(root: dict) -> list[list[dict]]:
    """One chapter -> topics (<=24 blocks / 12,000 chars) -> planning batches (document_feed.chapter_inputs).

    Block ids are numbered from 1 inside each batch, as the service's planner sees them."""
    topics = []
    for node in walk([root]):
        if not node.get("source"):
            continue
        groups, pages, chars = [], [], 0
        for raw in node["source"]:
            for page, text in ordered_passages(raw["page_index"], raw["text"]):
                if len(pages) == TOPIC_BLOCKS or chars + len(text) > TOPIC_CHARS:
                    groups.append(pages)
                    pages, chars = [], 0
                pages.append({"page_index": page, "text": text})
                chars += len(text)
        if pages:
            groups.append(pages)
        title = node["title"]
        for i, group in enumerate(groups, 1):
            topics.append({"id": f"topic-{len(topics) + 1}", "source": group,
                           "title": f"{title[:185]} ({i})" if len(groups) > 1 else title[:200]})
    batches, batch, chars, blocks = [], [], 0, 0
    for topic in topics:
        size = sum(len(page["text"]) for page in topic["source"])
        count = len(topic["source"])
        if batch and (len(batch) == PLAN_BATCH_TOPICS or chars + size > PLAN_BATCH_CHARS
                      or blocks + count > MAX_BATCH_BLOCKS):
            batches.append(batch)
            batch, chars, blocks = [], 0, 0
        batch.append(topic)
        chars += size
        blocks += count
    if batch:
        batches.append(batch)
    numbered = []
    for batch in batches:
        key, items = 0, []
        for topic in batch:
            out = []
            for page in topic["source"]:
                key += 1
                out.append({"id": key, "page_index": page["page_index"], "text": page["text"]})
            items.append({"id": topic["id"], "title": topic["title"], "blocks": out})
        numbered.append(items)
    return numbered


def resolve_layout(reels: list[dict], batch: list[dict], estimates: dict[str, float]) -> list[dict]:
    """plan_topics.resolve_reel_plan + validate_adaptive_plan: raises ValueError with the service's wording."""
    if not 1 <= len(reels) <= MAX_REELS_PER_PLAN:
        raise ValueError(f"Plan 1–{MAX_REELS_PER_PLAN} reels for a batch.")
    blocks = {b["id"]: {"topic_id": t["id"], "topic": t["title"], "page_index": b["page_index"], "text": b["text"]}
              for t in batch for b in t["blocks"]}
    if set(estimates) != {t["id"] for t in batch}:
        raise ValueError("Give one working-narration estimate for every topic in the batch.")
    validated, uses, assigned = [], dict.fromkeys(estimates, 0), set()
    for reel in reels:
        ids = reel.get("block_ids") or []
        if (not ids or len(set(ids)) != len(ids)
                or any(key not in blocks or key in assigned for key in ids)):
            raise ValueError("Use known source blocks and assign each block to at most one reel.")
        assigned.update(ids)
        sources = [{"block_id": key, **blocks[key]} for key in sorted(ids)]
        members = list(dict.fromkeys(source["topic_id"] for source in sources))
        for member in members:
            uses[member] += 1
        validated.append({"title": reel["title"], "objective": reel["objective"], "topic_ids": members,
                          "source": sources, "rationale": reel["rationale"]})
    if any(count == 0 for count in uses.values()):
        raise ValueError("The planner omitted a selected topic.")
    if any(count > max_episodes(estimates[topic]) for topic, count in uses.items()):
        raise ValueError("Split only above 80 seconds and use no more episodes than the voiceover can support.")
    for reel in validated:
        reel["merge"] = len(reel["topic_ids"]) > 1
        reel["split"] = any(uses[member] > 1 for member in reel["topic_ids"])
        if not reel["split"]:
            # A keep or merge owns the complete topic, even if the plan cited only key blocks.
            reel["source"] = [{"block_id": key, **block} for key, block in sorted(blocks.items())
                              if block["topic_id"] in reel["topic_ids"]]
    order, last, split_topics = list(estimates), 0, set()
    for reel in validated:
        ids = [block["block_id"] for block in reel["source"]]
        members = reel["topic_ids"]
        seconds = sum(estimates[member] for member in members)
        if ids[0] <= last:
            raise ValueError("Keep reels and their source blocks in chronological order.")
        last = ids[-1]
        if reel["merge"]:
            start = order.index(members[0])
            if (reel["split"] or len(members) != 2 or members != order[start:start + 2]
                    or estimates[members[0]] >= MERGE_BELOW_SECONDS or seconds > EPISODE_SECONDS[1]):
                raise ValueError("Merge only an unsplit topic under 25 seconds with the next selected topic, "
                                 "up to 80 seconds combined.")
            target = (max(1, 25 if seconds >= 25 else int(seconds * 0.8)), min(80, max(25, int(seconds * 1.2))))
        elif reel["split"]:
            if seconds <= SPLIT_ABOVE_SECONDS or ids != list(range(ids[0], ids[-1] + 1)):
                raise ValueError("Split only above 80 seconds, at contiguous source boundaries.")
            split_topics.update(members)
            target = EPISODE_SECONDS
        else:
            if seconds > SPLIT_ABOVE_SECONDS:
                raise ValueError("Split topics above 80 seconds into shorter coherent reels without omitting source.")
            target = (min(25, max(1, int(seconds * 0.8))), min(80, max(1, int(seconds * 1.2 + 1))))
        reel["target_seconds"] = list(target)
    covered = {block["block_id"] for reel in validated for block in reel["source"]}
    if any(key not in covered and block["topic_id"] in split_topics for key, block in blocks.items()):
        raise ValueError("Keep all source blocks in split topics; do not skip story beats.")
    return validated


def check_script(phrases: list[str], visuals: list[str], target_seconds) -> dict:
    """plan_topics.Draft.words: the service's checks on a drafted reel script."""
    problems = []
    if not 1 <= len(phrases) <= MAX_PHRASES:
        problems.append(f"use 1–{MAX_PHRASES} phrases (has {len(phrases)})")
    if any(not p.strip() or len(p.splitlines()) != 1 or len(p) > MAX_PHRASE_CHARS for p in phrases):
        problems.append(f"one nonblank line per phrase, at most {MAX_PHRASE_CHARS} characters")
    if len(visuals) != 3 or any(not v.strip() or len(v.splitlines()) != 1 for v in visuals):
        problems.append("exactly three one-line visual beats (hook, change, result)")
    if any(DOCUMENT_TALK.search(p) for p in phrases):
        problems.append("narrate the story or concept, not the document or its page numbers")
    words = sum(len(p.split()) for p in phrases)
    seconds = spoken_seconds(" ".join(phrases))
    low, high = target_seconds
    if not low <= seconds <= high:
        problems.append(f"length {seconds:.1f}s at {EFFECTIVE_WPM} wpm is outside {low}–{high}s "
                        f"({(low * EFFECTIVE_WPM + 59) // 60}–{high * EFFECTIVE_WPM // 60} words)")
    return {"words": words, "seconds": round(seconds, 1), "problems": problems}


def may_discard(node: dict, position: int, method: str) -> bool:
    """repair_pdf.review_outline: entries the outline review may drop (front matter, unanchored bookmarks)."""
    return not node.get("children") and (
        (method.startswith("PDF bookmarks") and not (node.get("bbox") or node.get("source")))
        or (position <= 12 and bool(FRONT_MATTER.fullmatch(node["title"].strip())))
    )
