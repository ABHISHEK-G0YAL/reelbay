"""Auto-tag an explicitly numbered, text-based PDF without AI discovery."""

import sys as _sys, pathlib as _pathlib  # noqa: E401
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import _env  # noqa: E402,F401  (restart under the reelbay Python env if one is set up)

import argparse
from collections import Counter
from contextlib import closing
from ctypes import byref, c_int, c_uint, c_ushort
from dataclasses import dataclass, field
from hashlib import file_digest
from io import BytesIO
from pathlib import Path
import re
import sys
import shutil
from statistics import mode
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import pypdfium2 as pdfium
from pypdfium2 import raw
from pypdf import PasswordType, PdfReader, PdfWriter
from pypdf.annotations import Link
from pypdf.constants import UserAccessPermissions

sys.path.insert(0, str(Path(__file__).resolve().parent))  # bundled helpers
from jsonio import save_json  # noqa: E402

MAX_PDF_PAGES = 1000


HEADING = re.compile(
    r"^(?:Chapter\s+(?P<chapter>\d+)\s*[:.\-]\s*|(?P<section>\d+(?:\.\d+)+)\.?\s+)(?P<title>\S.*)$",
    re.IGNORECASE,
)
BOOK_ID = re.compile(r"[A-Za-z0-9_-]+")
TAG_HEADING = re.compile(r"/H([1-6]?)")
REFERENCE_ENTRY = re.compile(
    r"(?P<name>[A-Za-z_][\w.]*)\s+\((?:https?://[^/\s]+)?/"
    r"(?:[\w.-]+/)*reference/api/(?P=name)/?\)"
)
PRINT_FURNITURE = re.compile(r"^(?:\d{1,2}/\d{1,2}/\d{4},\s+\d{1,2}:\d{2}|https?://\S+\s+\d+/\d+$)")
WEAK_TREE_METHODS = {"Heading font sizes", "No usable headings found."}
CONTENTS_ROW = re.compile(r"^(\d+)\.\s+(.+?)\s+(\d+)\s*[-–]\s*(\d+)$")
SECTION_LABEL = re.compile(r"^(\d+(?:\.\d+)+)\.?\s+([^\W\d_].*)$")
DEFINITION_LABEL = re.compile(r"^(?:[ivxlcdm]+|[a-z])[.)]\s+([^:]{2,65})\s*:\s*(.*)$", re.I)
NUMBERED_BOOKMARK = re.compile(r"^(\d+)[.)]?\s+(.+)$")
INDEXED_UNIT = re.compile(r"^(Unit|Chapter)\s+(\d+)\s+(.+?)\s+(\d+)$", re.I)
INDEXED_SECTION = re.compile(r"^(\d+(?:\.\d+)+)\s+(.+?)\s+(\d+)$")
PLAY_ACT = re.compile(r"^Act\s+([IVXLCDM]+|\d+)(?:\s*[:.–-]\s*.+)?$", re.I)
PLAY_SCENE = re.compile(r"^Scene\s+([IVXLCDM]+|\d+)(?:\s*[:.–-]\s*.+)?$", re.I)


@dataclass
class Topic:
    id: str
    title: str
    number: str
    page_index: int
    bbox: tuple[float, float, float, float]
    passage: list[tuple[int, str]] = field(default_factory=list)
    children: list["Topic"] = field(default_factory=list)

    def as_json(self) -> dict:
        pages: dict[int, list[str]] = {}
        for page, text in self.passage:
            pages.setdefault(page, []).append(text)
        return {
            "id": self.id, "number": self.number, "title": self.title,
            "page_index": self.page_index, "bbox": self.bbox,
            "source": [{"page_index": page, "text": " ".join(lines)} for page, lines in pages.items()],
            "children": [child.as_json() for child in self.children],
        }


def iter_lines(text_page, *, with_font_size=False, with_style=False):
    chars, boxes = [], []
    font_size = 0
    first = 0

    def line():
        result = ("".join(chars).strip(), bounds(boxes))
        if with_style:
            rgba = [c_uint() for _ in range(4)]
            raw.FPDFText_GetFillColor(text_page, first, *(byref(value) for value in rgba))
            weight = raw.FPDFText_GetFontWeight(text_page, first)
            return (*result, (weight >= 600, tuple(value.value for value in rgba[:3])))
        return (*result, font_size) if with_font_size else result

    for index in range(text_page.count_chars()):
        char = text_page.get_text_range(index, 1, force_this=True)
        if char in ("\r", "\n"):
            if boxes:
                yield line()
            chars, boxes = [], []
            font_size = 0
        elif char:
            chars.append(char)
            if not char.isspace():
                if not boxes:
                    first = index
                boxes.append(text_page.get_charbox(index))
                if with_font_size:
                    font_size = max(font_size, raw.FPDFText_GetFontSize(text_page, index))
    if boxes:
        yield line()


def bounds(boxes):
    return (min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes))


def nest_headings(headings):
    roots, stack = [], []
    for level, node in headings:
        while stack and stack[-1][0] >= level:
            stack.pop()
        (stack[-1][1]["children"] if stack else roots).append(node)
        stack.append((level, node))
    return roots


def marked_page_text(document, page_index):
    parts = {}
    with closing(document[page_index]) as page, closing(page.get_textpage()) as text_page:
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT], max_depth=1):
            for index in range(raw.FPDFPageObj_CountMarks(obj)):
                mark = raw.FPDFPageObj_GetMark(obj, index)
                content_id = c_int()
                if not raw.FPDFPageObjMark_GetParamIntValue(mark, b"MCID", byref(content_id)):
                    continue
                size = raw.FPDFTextObj_GetText(obj, text_page, None, 0)
                if size > 2:
                    buffer = (c_ushort * (size // 2))()
                    raw.FPDFTextObj_GetText(obj, text_page, buffer, size)
                    parts.setdefault(content_id.value, []).append(bytes(buffer).decode("utf-16-le").rstrip("\0"))
    return {key: "".join(text) for key, text in parts.items()}


def structured_headings(reader, document, structure):
    roles = structure["/RoleMap"] if "/RoleMap" in structure else {}
    pages = {page.indirect_reference: index for index, page in enumerate(reader.pages)}
    marked_text = {}
    seen = set()

    def walk(child, page=None, heading=None, depth=0):
        child = child.get_object() if hasattr(child, "get_object") else child
        if isinstance(child, list):
            for item in child:
                yield from walk(item, page, heading, depth)
        elif isinstance(child, int) and heading is not None and page in pages:
            index = pages[page]
            if index not in marked_text:
                marked_text[index] = marked_page_text(document, index)
            if text := marked_text[index].get(child):
                heading["parts"].append(text)
                if heading["page_index"] is None:
                    heading["page_index"] = index
        elif isinstance(child, dict):
            if id(child) in seen:
                return
            seen.add(id(child))
            page = child.get("/Pg", page)
            role = child.get("/S")
            role = roles.get(role, role) if role else ""
            if role in ("/Sect", "/Part"):
                depth += 1
            match = TAG_HEADING.fullmatch(role) if isinstance(role, str) else None
            if match:
                node = {"parts": [], "page_index": pages.get(page), "children": []}
                yield (int(match[1]) if match[1] else max(1, depth), node)
                heading = node
            if "/MCID" in child:
                yield from walk(child["/MCID"], page, heading, depth)
            yield from walk(child.get("/K"), page, heading, depth)
            if match:
                if not heading["parts"] and child.get("/ActualText"):
                    heading["parts"].append(str(child["/ActualText"]))
                if not heading["parts"] and child.get("/T"):
                    heading["parts"].append(str(child["/T"]))

    headings = list(walk(structure.get("/K")))
    for _, node in headings:
        node["title"] = " ".join(" ".join(node.pop("parts")).split())
    return nest_headings((level, node) for level, node in headings if node["title"])


def styled_headings(document):
    lines = []
    for index in range(len(document)):
        with closing(document[index]) as page, closing(page.get_textpage()) as text_page:
            lines.extend((index, text, bbox, round(size, 1))
                         for text, bbox, size in iter_lines(text_page, with_font_size=True) if size > 0)
    if not lines:
        return []
    body_size = mode(size for _, text, _, size in lines if len(text) >= 30) if any(
        len(text) >= 30 for _, text, _, _ in lines
    ) else mode(size for _, _, _, size in lines)
    candidates = [(index, text, bbox, size) for index, text, bbox, size in lines
                  if size >= body_size * 1.2 and len(text) <= 140 and any(char.isalpha() for char in text)]
    sizes = sorted({size for _, _, _, size in candidates}, reverse=True)
    return nest_headings(
        (sizes.index(size) + 1, {"id": f"topic_{order}", "title": text, "page_index": index,
                                "bbox": bbox, "children": []})
        for order, (index, text, bbox, size) in enumerate(candidates, 1)
    )


def locate_bookmarks(document, chapters):
    page_lines = {}
    located = 0

    def normalize(text):
        return " ".join(text.casefold().split())

    def locate(nodes, prefix="topic"):
        nonlocal located
        for order, node in enumerate(nodes, 1):
            topic_id = f"{prefix}_{order}"
            index = node["page_index"]
            if index is not None:
                if index not in page_lines:
                    with closing(document[index]) as page, closing(page.get_textpage()) as text_page:
                        page_lines[index] = list(iter_lines(text_page))
                title = normalize(node["title"])
                matches = [bbox for text, bbox in page_lines[index] if normalize(text) == title]
                if not matches and (numbered := NUMBERED_BOOKMARK.fullmatch(title)):
                    matches = [bbox for text, bbox in page_lines[index] if normalize(text) == numbered[2]]
                if len(matches) == 1:
                    node.update(id=topic_id, bbox=matches[0])
                    located += 1
            locate(node["children"], topic_id)

    locate(chapters)
    return located


def positioned_lines(document, index):
    with closing(document[index]) as page, closing(page.get_textpage()) as text:
        return list(iter_lines(text))


def attach_recovered_sources(document, nodes, *, visual_order=False, page_lines=None):
    if not nodes:
        return
    by_page = {}
    for node in nodes:
        by_page.setdefault(node["page_index"], []).append(node)
        node["source"] = []
    active = None
    for index in range(min(by_page), len(document)):
        lines = positioned_lines(document, index) if page_lines is None else page_lines(index)
        if visual_order:
            lines = sorted(lines, key=lambda line: (-line[1][3], line[1][0]))
        pending = list(by_page.get(index, []))
        for text, box in lines:
            if pending:
                anchor = pending[0]["bbox"]
                if all((box[0] >= anchor[0] - 1, box[1] >= anchor[1] - 1,
                        box[2] <= anchor[2] + 1, box[3] <= anchor[3] + 1)):
                    active = pending.pop(0)
            if active is None or PRINT_FURNITURE.match(text):
                continue
            anchor = active["bbox"]
            if index == active["page_index"] and (box[0] >= anchor[0] - 2 and box[1] >= anchor[1] - 2
                    and box[2] <= anchor[2] + 2 and box[3] <= anchor[3] + 2):
                continue
            source = active["source"]
            if not source or source[-1]["page_index"] != index:
                source.append({"page_index": index, "text": text})
            else:
                source[-1]["text"] += "\n" + text


def play_topics(document):
    acts, headings = [], []
    seen_acts, scenes = set(), set()
    for index in range(len(document)):
        for text, box in positioned_lines(document, index):
            if match := PLAY_ACT.fullmatch(text):
                key = match[1].casefold()
                if key in seen_acts:
                    continue
                seen_acts.add(key)
                scenes = set()
                act = {"id": f"act_{key}", "title": text, "page_index": index, "bbox": box, "children": []}
                headings.append(act)
                acts.append(act)
            elif acts and (match := PLAY_SCENE.fullmatch(text)):
                key = match[1].casefold()
                if key in scenes:
                    continue
                scenes.add(key)
                scene = {"id": f"{acts[-1]['id']}_scene_{key}", "title": text, "page_index": index,
                         "bbox": box, "children": []}
                acts[-1]["children"].append(scene)
                headings.append(scene)
    if not acts or any(not act["children"] for act in acts) or len(headings) - len(acts) < 2:
        return []
    attach_recovered_sources(document, headings)
    return acts


def indexed_contents_topics(document):
    """Use a printed index's labels only when their destinations have body evidence."""
    pages = {}

    def read(index):
        if index not in pages:
            pages[index] = positioned_lines(document, index)
        return pages[index]

    def unit_box(lines, label, number):
        for text, box in lines:
            if re.match(rf"^{label}\s+{number}\b", text, re.I):
                return box
            if text.casefold() == label.casefold():
                for digit, digit_box in lines:
                    if (digit == number and abs(box[0] - digit_box[0]) < 45
                            and 0 <= box[1] - digit_box[3] < 45):
                        return bounds((box, digit_box))
        return None

    def words(text):
        return re.findall(r"[^\W\d_]+", text.casefold())

    def section_box(lines, number, title):
        for i, (text, box) in enumerate(lines):
            if not re.match(rf"^{re.escape(number)}\s", text):
                continue
            views = [(text, box)]
            for following, other in lines[i + 1:i + 6]:
                previous = views[-1][1]
                if (not 0 <= previous[3] - other[3] < 30 or abs(box[0] - other[0]) > 65
                        or SECTION_LABEL.match(following)):
                    break
                views.append((following, other))
            expected = words(title)
            for end in range(1, len(views) + 1):
                actual = iter(words(" ".join(text for text, _ in views[:end])))
                if expected and all(any(token == word for token in actual) for word in expected):
                    return bounds([rect for _, rect in views[:end]])
        return None

    contents = next((index for index in range(min(25, len(document))) if any(
        text.casefold() in ("contents", "table of contents") for text, _ in read(index))), None)
    if contents is None:
        return []
    units = []
    for index in range(contents, min(contents + 5, len(document))):
        labels = [text for text, _ in read(index)]
        for i, text in enumerate(labels):
            unit = INDEXED_UNIT.fullmatch(text)
            if not unit and re.match(r"^(?:Unit|Chapter)\s+\d+\s", text, re.I) and i + 1 < len(labels):
                unit = INDEXED_UNIT.fullmatch(f"{text} {labels[i + 1]}")
            if unit:
                label, number, title, printed = unit.groups()
                if units and (int(number) <= int(units[-1][1]) or int(printed) <= units[-1][3]):
                    continue
                units.append((label, number, title, int(printed), []))
            elif units and (section := INDEXED_SECTION.fullmatch(text)) and section[1].startswith(units[-1][1] + "."):
                units[-1][4].append((section[1], section[2], int(section[3])))
    if len(units) < 2 or not any(unit[4] for unit in units):
        return []
    label, number, _, printed, _ = units[0]
    for first in range(contents + 1, min(contents + 13, len(document))):
        if unit_box(read(first), label, number) is None:
            continue
        offset = first - printed
        if units[-1][3] + offset >= len(document):
            continue
        roots, headings = [], []
        for index, (label, number, title, printed, sections) in enumerate(units):
            page = printed + offset
            if (box := unit_box(read(page), label, number)) is None:
                break
            root = {"id": f"topic_{number}", "number": number, "title": title, "page_index": page,
                    "bbox": box, "children": []}
            roots.append(root)
            headings.append(root)
            stop = units[index + 1][3] + offset if index + 1 < len(units) else len(document)
            parents = {number: root}
            for section, title, printed in sections:
                page = printed + offset
                if not root["page_index"] <= page < stop or section in parents:
                    continue
                parent = parents.get(section.rpartition(".")[0])
                if parent is None or (box := section_box(read(page), section, title)) is None:
                    continue
                node = {"id": f"topic_{section.replace('.', '_')}", "number": section, "title": title,
                        "page_index": page, "bbox": box, "children": []}
                parent["children"].append(node)
                parents[section] = node
                headings.append(node)
        if len(roots) == len(units) and any(root["children"] for root in roots):
            attach_recovered_sources(
                document, headings, visual_order=True,
                page_lines=lambda index: pages[index] if index in pages else positioned_lines(document, index),
            )
            return roots
    return []


def contents_topics(document):
    def read_page(index, *, styled=False):
        with closing(document[index]) as page, closing(page.get_textpage()) as text:
            return list(iter_lines(text, with_style=styled))

    def title_key(text):
        return "".join(char for char in text.casefold() if char.isalnum())

    def chapter_box(lines, number, title):
        key = title_key(title)
        matches = [box for text, box in lines if title_key(text) in (key, str(number) + key)]
        return max(matches, key=lambda box: box[3], default=None)

    for contents_index in range(min(25, len(document))):
        lines = [text for text, _ in read_page(contents_index)]
        if not any(text.casefold() in ("contents", "table of contents") for text in lines):
            continue
        rows = []
        for i, text in enumerate(lines):
            match = CONTENTS_ROW.fullmatch(text)
            if not match and i + 1 < len(lines) and re.match(r"^\d+\.\s", text):
                match = CONTENTS_ROW.fullmatch(f"{text} {lines[i + 1]}")
            if match:
                number, title, start, end = match.groups()
                number, start, end = int(number), int(start), int(end)
                if number == len(rows) + 1 and 0 < start <= end and (not rows or start == rows[-1][3] + 1):
                    rows.append((number, title, start, end))
        if len(rows) < 3:
            continue
        number, title, start, _ = rows[0]
        for first in range(contents_index + 1, min(contents_index + 11, len(document))):
            if chapter_box(read_page(first), number, title) is None:
                continue
            offset = first - start
            if rows[-1][3] + offset >= len(document):
                continue
            chapters = []
            for number, title, start, end in rows:
                page_index = start + offset
                box = chapter_box(read_page(page_index), number, title)
                if box is None:
                    break
                chapters.append((Topic(f"topic_{number}", title, str(number), page_index, box), end + offset))
            if len(chapters) == len(rows):
                return [chapter.as_json() for chapter in textbook_sections(document, chapters)]
    return []


def textbook_sections(document, chapters, *, mixed_section_styles=False):
    for chapter, end in chapters:
        pages = []
        for index in range(chapter.page_index, end + 1):
            with closing(document[index]) as page, closing(page.get_textpage()) as text:
                lines = list(iter_lines(text, with_style=True))
                midpoint = page.get_width() / 2
            exercise = next((box[1] for label, box, _ in lines if label.casefold() in
                             ("exercise", "exercises")), None)
            if exercise is not None:
                lines = [line for line in lines if line[1][1] > exercise]
            lines = [line for line in lines if line[1] != chapter.bbox or index != chapter.page_index]
            # PDF text stream order can interleave the two printed columns.
            lines.sort(key=lambda line: (not mixed_section_styles and line[1][0] >= midpoint,
                                         -line[1][3], line[1][0]))
            pages.append((index, lines))
            if exercise is not None:
                break

        def section(text, style):
            match = SECTION_LABEL.fullmatch(text)
            return match if style[0] and match and match[1].split(".")[0] == chapter.number else None

        styles = Counter(style for _, lines in pages for text, _, style in lines if section(text, style))
        if not styles:
            yield chapter
            continue
        main_style = styles.most_common(1)[0][0]
        depth_styles = {}
        if mixed_section_styles:
            counts = {}
            for _, lines in pages:
                for text, _, style in lines:
                    if match := section(text, style):
                        counts.setdefault(match[1].count("."), Counter())[style] += 1
            depth_styles = {depth: counts.most_common(1)[0][0] for depth, counts in counts.items()}
        sections = {chapter.number: chapter}
        active = topic = chapter
        subheading = None

        def child(parent, title, page_index, box):
            node = Topic(f"{parent.id}_sub_{len(parent.children) + 1}", title, "", page_index, box)
            parent.children.append(node)
            return node

        for page_index, lines in pages:
            cursor = 0
            while cursor < len(lines):
                text, box, style = lines[cursor]
                cursor += 1
                match = section(text, style)
                numbered = match and style == depth_styles.get(match[1].count("."), main_style)
                colored_subheading = (topic is not chapter and style[0] and style != main_style
                                      and max(style[1]) - min(style[1]) >= 60)
                if numbered or colored_subheading:
                    while cursor < len(lines) and not text.endswith((":", ".", "?", "!")) and ":" not in text:
                        following, next_box, next_style = lines[cursor]
                        if (next_style != style or section(following, next_style)
                                or DEFINITION_LABEL.fullmatch(following)
                                or abs(next_box[0] - box[0]) > 32
                                or not 0 <= box[1] - next_box[3] <= 16
                                or not following[0].isalpha()):
                            break
                        text += " " + following
                        box = bounds((box, next_box))
                        cursor += 1
                if numbered:
                    number = match[1]
                    parent = sections.get(number.rpartition(".")[0])
                    if parent is None or number in sections:
                        continue
                    title = text[match.start(2):]
                    topic = active = Topic(f"topic_{number.replace('.', '_')}", title.rstrip(" :"),
                                           number, page_index, box)
                    sections[number] = topic
                    parent.children.append(topic)
                    subheading = None
                elif topic is not chapter and style[0] and (definition := DEFINITION_LABEL.fullmatch(text)):
                    title, remainder = definition.groups()
                    active = child(topic if colored_subheading else subheading or topic,
                                   title.strip(), page_index, box)
                    if colored_subheading:
                        subheading = active
                    if remainder:
                        active.passage.append((page_index, remainder))
                elif (colored_subheading and 5 < len(text) <= 80
                      and text.endswith(":") and text[0].isalpha() and ":" not in text[:-1]):
                    subheading = active = child(topic, text.rstrip(" :"), page_index, box)
                elif active is not chapter and any(char.isalpha() for char in text):
                    active.passage.append((page_index, text))
        yield chapter


def enrich_reference_entries(reader, document, chapters):
    headings = {}

    def collect(nodes):
        for node in nodes:
            headings[node["page_index"], node["title"]] = node
            collect(node["children"])

    collect(chapters)
    active = parent = None
    generated = []
    seen = set()
    for page_index in range(len(document)):
        with closing(document[page_index]) as page, closing(page.get_textpage()) as text_page:
            for line_index, (text, bbox) in enumerate(iter_lines(text_page)):
                if node := headings.get((page_index, text)):
                    parent, active = node, None
                elif match := REFERENCE_ENTRY.fullmatch(text):
                    name = match["name"]
                    key = (id(parent), name)
                    active = None
                    if key not in seen:
                        seen.add(key)
                        active = {"id": f"reference_{page_index}_{line_index}", "title": name,
                                  "page_index": page_index, "bbox": bbox, "children": [], "source": []}
                        generated.append((parent, active))
                elif text.startswith("Except as otherwise noted, the content of this page is licensed"):
                    active = None
                elif active and text and not PRINT_FURNITURE.match(text):
                    if not active["source"] or active["source"][-1]["page_index"] != page_index:
                        active["source"].append({"page_index": page_index, "text": text})
                    else:
                        active["source"][-1]["text"] += " " + text
                    if "link_bbox" not in active and len(text.split()) >= 5:
                        anchor = bbox
                        if overlaps_existing_link(reader, page_index, anchor):
                            with closing(text_page.search(" ".join(text.split()[:5]), match_case=True)) as search:
                                hit = search.get_next()
                                if hit and not search.get_next():
                                    start, count = hit
                                    anchor = bounds([text_page.get_charbox(i) for i in range(start, start + count)])
                        if not overlaps_existing_link(reader, page_index, anchor):
                            active.update(link_bbox=anchor, link_page_index=page_index)
    count = 0
    if len(generated) >= 2:
        for parent, node in generated:
            if node["source"]:
                (parent["children"] if parent is not None else chapters).append(node)
                count += 1
    return count


def overlaps_existing_link(reader, index, bbox):
    left, bottom, right, top = bbox
    for reference in reader.pages[index].get("/Annots", []):
        annotation = reference.get_object()
        if annotation.get("/Subtype") == "/Link" and (rect := annotation.get("/Rect")):
            x1, y1, x2, y2 = rect
            if left < max(x1, x2) and right > min(x1, x2) and bottom < max(y1, y2) and top > min(y1, y2):
                return True
    return False


def add_chapter_sources(document, chapters):
    """Fill chapter-only outlines whose nodes have page anchors but no body passages."""
    for index, node in enumerate(chapters):
        start = node["page_index"]
        stop = chapters[index + 1]["page_index"] if index + 1 < len(chapters) else len(document)
        if node["children"] or node.get("source") or start is None or stop is None or start >= stop:
            continue
        if (not re.match(r"^(?:chapter|part|book)\b", node["title"], re.IGNORECASE)
                and not (node.get("bbox") and NUMBERED_BOOKMARK.fullmatch(node["title"].strip()))):
            continue
        pages = []
        for page_index in range(start, stop):
            with closing(document[page_index]) as page, closing(page.get_textpage()) as text_page:
                lines, previous = [], None
                for text, box in iter_lines(text_page):
                    if not text or PRINT_FURNITURE.match(text):
                        continue
                    if page_index == start and (heading := node.get("bbox")) and box[1] >= heading[1]:
                        continue
                    if previous and previous[1] - box[3] > max(previous[3] - previous[1], box[3] - box[1]) * 0.65:
                        lines.append("\n\n")
                    lines.append(text + " ")
                    previous = box
                if text := "".join(lines).strip():
                    pages.append({"page_index": page_index, "text": text})
        if pages:
            node.setdefault("id", f"chapter_{index}_{start}")
            node["source"] = pages


def inspect_pdf_tree(source: Path) -> dict:
    reader = PdfReader(source)
    if reader.is_encrypted:
        if reader.decrypt("") == PasswordType.NOT_DECRYPTED:
            raise ValueError("This PDF requires a password to open. Use an authorized copy that opens without a password.")
        permissions = reader.user_access_permissions
        if permissions is not None and not permissions & UserAccessPermissions.EXTRACT:
            raise ValueError("This PDF opens without a password, but its permissions prohibit text extraction.")
        raise ValueError("This PDF opens without a password, but encrypted PDFs are not supported for hierarchy extraction.")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError(f"Use a PDF excerpt with no more than {MAX_PDF_PAGES:,} pages.")

    def bookmark_nodes(entries):
        nodes = []
        for entry in entries:
            if isinstance(entry, list):
                children = bookmark_nodes(entry)
                if nodes:
                    nodes[-1]["children"].extend(children)
                else:
                    nodes.extend(children)
            else:
                page = reader.get_destination_page_number(entry)
                nodes.append({"title": str(entry.title), "page_index": page if page >= 0 else None,
                              "children": []})
        return nodes

    with closing(pdfium.PdfDocument(source)) as document:
        structure = reader.root_object.get("/StructTreeRoot")
        result = {"has_pdf_tags": structure is not None, "tagging": "not_generated", "chapters": []}
        if structure is not None and (chapters := structured_headings(reader, document, structure.get_object())):
            result.update(method="PDF structure headings", tagging="existing", chapters=chapters)
        elif chapters := bookmark_nodes(reader.outline):
            result.update(method="PDF bookmarks", tagging="bookmarks", chapters=chapters)
            if structure is None and (count := locate_bookmarks(document, chapters)):
                result.update(tagging="generated", generated_from_bookmarks=count)
        elif chapters := contents_topics(document):
            result.update(method="Printed contents and body headings", tagging="generated", chapters=chapters)
        elif chapters := indexed_contents_topics(document):
            result.update(method="Indexed units and body headings", tagging="generated", chapters=chapters)
        else:
            try:
                roots, _ = numbered_topics(reader, document, with_passages=False)
                chapters = [root.as_json() for root in roots]
                method = "Numbered headings"
            except ValueError:
                chapters = styled_headings(document)
                method = "Heading font sizes"
            if chapters:
                result.update(method=method, tagging="generated", chapters=chapters)
            else:
                result["method"] = "No usable headings found."
        if result["method"] in WEAK_TREE_METHODS and (chapters := play_topics(document)):
            result.update(method="Act and scene headings", tagging="generated", chapters=chapters)
        add_chapter_sources(document, result["chapters"])
        if count := enrich_reference_entries(reader, document, result["chapters"]):
            result["generated_reference_topics"] = count
            result["method"] += " + individual API entries" if result["tagging"] != "not_generated" else ""
            if result["tagging"] == "not_generated":
                result.update(method="Individual API entries", tagging="generated")
    return result


def annotate_pdf_tree(source: Path, result: dict, base_url: str) -> bytes:
    if result["tagging"] != "generated" and not result.get("generated_reference_topics"):
        raise ValueError("No auto-generated topic tags are available for download.")
    reader = PdfReader(source)
    with source.open("rb") as pdf:
        book_id = file_digest(pdf, "sha256").hexdigest()
    writer = PdfWriter(clone_from=reader)

    def add_links(nodes):
        for node in nodes:
            if "bbox" in node:
                index, bbox = node["page_index"], node["bbox"]
                if overlaps_existing_link(reader, index, bbox) and "link_bbox" in node:
                    index, bbox = node["link_page_index"], node["link_bbox"]
                if not overlaps_existing_link(reader, index, bbox):
                    writer.add_annotation(index, Link(
                        rect=bbox, url=f"{base_url}/books/{book_id}/topics/{node['id']}/watch",
                    ))
            add_links(node["children"])

    add_links(result["chapters"])
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def numbered_topics(reader, document, *, with_passages=True):
    topics: dict[str, Topic] = {}
    roots: list[Topic] = []
    active: Topic | None = None
    for index, pdf_page in enumerate(reader.pages):
        if with_passages and (pdf_page.rotation or tuple(pdf_page.cropbox) != tuple(pdf_page.mediabox)):
            raise ValueError(f"Page {index + 1}: rotated or cropped pages are outside this checkpoint")
        with closing(document[index]) as page, closing(page.get_textpage()) as text_page:
            for text, bbox in iter_lines(text_page):
                heading = HEADING.fullmatch(text)
                if not heading:
                    if with_passages and active and text:
                        active.passage.append((index, text))
                    continue
                number = heading["chapter"] or heading["section"]
                if number in topics:
                    raise ValueError(f"Repeated heading {number}; use an excerpt without a duplicated contents page")
                parent, _, _ = number.rpartition(".")
                if parent and parent not in topics:
                    raise ValueError(f"Heading {number} has no preceding parent {parent}")
                left, bottom, right, top = bbox
                box = pdf_page.mediabox
                if not (box.left <= left < right <= box.right and box.bottom <= bottom < top <= box.top):
                    raise ValueError(f"Invalid tag rectangle on page {index + 1}: {text}")
                active = Topic("topic_" + number.replace(".", "_"), heading["title"], number, index, bbox)
                topics[number] = active
                (topics[parent].children if parent else roots).append(active)
    if not roots or not any(node.children for node in roots):
        raise ValueError("No PDF bookmarks or supported numbered chapter/topic headings found. Scans need OCR first.")
    return roots, topics


def tag_pdf(source: Path, output: Path, base_url: str) -> dict:
    if output.exists():
        raise ValueError("Choose a new output directory to preserve existing artifacts")
    if not BOOK_ID.fullmatch(output.name):
        raise ValueError("Output directory name must be a URL-safe book ID")
    url = urlsplit(base_url)
    if url.scheme not in ("http", "https") or not url.hostname or url.query or url.fragment:
        raise ValueError("Base URL must be an HTTP(S) URL without query or fragment")
    reader = PdfReader(source)
    writer = PdfWriter(clone_from=reader)
    with closing(pdfium.PdfDocument(source)) as document:
        roots, topics = numbered_topics(reader, document)
    for topic in topics.values():
        writer.add_annotation(topic.page_index, Link(
            rect=topic.bbox, url=f"{base_url.rstrip('/')}/books/{output.name}/topics/{topic.id}/watch",
        ))
    result = {"book_id": output.name, "coordinates": "PDF user space, bottom-left origin, zero-based pages",
              "chapters": [root.as_json() for root in roots]}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".tag-", dir=output.parent) as workspace:
        staging = Path(workspace) / output.name
        staging.mkdir()
        shutil.copyfile(source, staging / "original.pdf")
        writer.write(staging / "interactive.pdf")
        save_json(staging / "topics.json", result)
        staging.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base-url", default="http://localhost:8000",
                        help="Prefix for the per-topic links written into interactive.pdf")
    args = parser.parse_args()
    try:
        tag_pdf(args.source, args.output, args.base_url)
    except (ValueError, OSError, pdfium.PdfiumError) as error:
        parser.exit(1, f"PDF tagging failed: {error}\n")
    print(args.output / "interactive.pdf")
