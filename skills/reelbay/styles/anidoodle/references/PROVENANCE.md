# Anidoodle gallery preview attribution

Copyright 2026 Alex Greenshpun. The artwork comes from the
[Anidoodle style gallery](https://github.com/alexgreensh/anidoodle/blob/4c782c89199ed27ab6394b9b1a744eb61e9fc159/assets/styles.jpg),
redistributed under the [Apache License 2.0](../LICENSE) with the
[upstream notice](../NOTICE). Reels crops each source plate
out of the catalog, fits it in a portrait frame, and creates a four-second
silent detail move. These are reframed reference plates, not upstream
drawing films or AI-generated subject motion. No sound pack, reference
painting, upstream engine or executable code is distributed with them.

To rebuild, supply the pinned gallery JPEG to
`PYTHONPATH=. .venv/bin/python examples/render_anidoodle_previews.py /path/to/styles.jpg`
from the repository root. The command checks its SHA-256 before using it.
The catalog order matches the gallery rows from left to right.
