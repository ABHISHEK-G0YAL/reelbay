"""Run native Manim source inside the Mac renderer's restricted process."""

import contextlib
from pathlib import Path
import resource
import runpy
import shutil
import sys


def main() -> None:
    packages, frame_count = sys.argv[1:]
    count = int(frame_count)
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    resource.setrlimit(resource.RLIMIT_FSIZE, (128 * 1024 * 1024,) * 2)
    sys.path.append(packages)
    output = sys.stdout.buffer
    with contextlib.redirect_stdout(sys.stderr):
        from manim import Scene, tempconfig

        with tempconfig({
            "renderer": "cairo", "pixel_width": 720, "pixel_height": 1280, "frame_rate": 30,
            "frame_width": 4.5, "frame_height": 8, "media_dir": str(Path.cwd() / "media"),
            "output_file": "shot", "disable_caching": True, "progress_bar": "none",
            "write_to_movie": True, "preview": False, "verbosity": "WARNING",
        }):
            authored = runpy.run_path("shot.py", init_globals={"SHOT_SECONDS": count / 30})
            scene_type = authored.get("Shot")
            if not isinstance(scene_type, type) or not issubclass(scene_type, Scene) or scene_type is Scene:
                raise ValueError("Define class Shot(Scene) in shot.py.")
            scene = scene_type()
            scene.render()
            movie = Path(scene.renderer.file_writer.movie_file_path)
    with movie.open("rb") as clip:
        shutil.copyfileobj(clip, output)


if __name__ == "__main__":
    main()
