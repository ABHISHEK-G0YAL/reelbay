"""Run reelbay scripts with the Python environment setup.py prepared (~/.reelbay/venv or a reused env).

Imported first by every script that needs third-party packages. If a configured environment exists and this
process is not already running in it, the script restarts itself there, so plain `python3 script.py` works.
"""

import json
import os
import sys
from pathlib import Path


def _target() -> str | None:
    home = Path(os.environ.get("REELBAY_HOME", Path.home() / ".reelbay")).expanduser()
    try:
        python = json.loads((home / "config.json").read_text()).get("python")
    except (OSError, ValueError):
        python = None
    if not python:
        python = str(home / "venv" / "bin" / "python")
    return python if Path(python).exists() else None


if not os.environ.get("REELBAY_NO_REEXEC") and not os.environ.get("REELBAY_REEXEC"):
    target = _target()
    if target and Path(sys.prefix).resolve() != Path(target).parent.parent.resolve():
        os.environ["REELBAY_REEXEC"] = "1"
        os.execv(target, [target, *sys.orig_argv[1:]] if sys.orig_argv[1:2] != ["-c"] else [target, *sys.argv])
