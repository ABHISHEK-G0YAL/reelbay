#!/usr/bin/env python3
"""Read a PDF's chapter tree the way document-reels does (pdf_topics.inspect_pdf_tree).

  book_tree.py read <book.pdf> <project>/book     write original.pdf, tree.json and topics.json; list the outline
  book_tree.py drop <project>/book <n> [<n>...]   discard outline entries marked may_discard (front matter)

The tree comes from PDF structure headings, then bookmarks, then printed contents, then numbered headings, then
heading sizes, the same order as the service. Chapters are the tree's top-level entries; reelbay works through
them one at a time.
"""

import sys as _sys, pathlib as _pathlib  # noqa: E401
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import _env  # noqa: E402,F401  (restart under the reelbay Python env if one is set up)

import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from jsonio import save_json  # noqa: E402
from plan_rules import may_discard, walk  # noqa: E402


def number_chapters(roots: list[dict]) -> list[dict]:
    for position, root in enumerate(roots, 1):
        root["id"], root["number"] = f"ch{position:02d}", str(position)
        for index, child in enumerate(walk(root.get("children", [])), 1):
            child.setdefault("id", f"{root['id']}-{index}")
    return roots


def outline(book: Path) -> None:
    tree = json.loads((book / "tree.json").read_text())
    print(f"method: {tree['method']}")
    for position, node in enumerate(walk(tree["chapters"]), 1):
        words = sum(len(s["text"].split()) for s in node.get("source", []))
        page = node["page_index"] + 1 if node.get("page_index") is not None else "-"
        flag = "  may_discard" if node.get("may_discard") else ""
        print(f"  {position:>3}. {node['title'][:70]:<70} p.{page:<5} {words:>6} words{flag}")


def read(pdf: Path, book: Path) -> None:
    from pdf_topics import inspect_pdf_tree
    if book.exists():
        raise SystemExit(f"{book} exists: choose a new folder (nothing was overwritten)")
    result = inspect_pdf_tree(pdf)
    if not result["chapters"]:
        raise SystemExit(f"No usable headings found ({result['method']}). A scan needs OCR first.")
    for position, node in enumerate(walk(result["chapters"]), 1):
        node["may_discard"] = may_discard(node, position, result["method"])
    book.mkdir(parents=True)
    shutil.copyfile(pdf, book / "original.pdf")
    save_json(book / "tree.json", result)
    save_json(book / "topics.json", {"title": pdf.stem, "method": result["method"],
                                     "chapters": number_chapters(json.loads(json.dumps(result["chapters"])))})
    outline(book)


def drop(book: Path, numbers: list[str]) -> None:
    tree = json.loads((book / "tree.json").read_text())
    entries = list(walk(tree["chapters"]))
    chosen = {int(n) for n in numbers}
    for n in chosen:
        if not 1 <= n <= len(entries) or not entries[n - 1].get("may_discard"):
            raise SystemExit(f"entry {n} is not marked may_discard; only front matter can be dropped")
    if len(chosen) == len(entries):
        raise SystemExit("keep the outline: every entry would be dropped")
    gone = {id(entries[n - 1]) for n in chosen}

    def keep(nodes):
        return [dict(node, children=keep(node.get("children", []))) for node in nodes if id(node) not in gone]

    tree["chapters"] = keep(tree["chapters"])
    save_json(book / "tree.json", tree)
    topics = json.loads((book / "topics.json").read_text())
    topics["chapters"] = number_chapters(json.loads(json.dumps(tree["chapters"])))
    save_json(book / "topics.json", topics)
    outline(book)


def main() -> None:
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == "read":
        read(Path(args[1]), Path(args[2]))
    elif len(args) >= 3 and args[0] == "drop":
        drop(Path(args[1]), args[2:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
