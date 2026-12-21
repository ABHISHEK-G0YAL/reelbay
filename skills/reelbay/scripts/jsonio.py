"""Small shared helpers (atomic JSON writes) so the bundled tools run without the Reels service."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def save_json(path: Path, data: object) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        pending = Path(output.name)
        try:
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.flush()
            pending.replace(path)
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
