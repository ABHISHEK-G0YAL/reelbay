"""Check a finished reel against its narration and the Phase 1 delivery format."""

import sys as _sys, pathlib as _pathlib  # noqa: E401
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import _env  # noqa: E402,F401  (restart under the reelbay Python env if one is set up)

import argparse
from array import array
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from typing import Annotated, Literal
import wave

from pydantic import BaseModel, ConfigDict, Field


class Cue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(min_length=1)]
    start: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    end: Annotated[float, Field(gt=0, allow_inf_nan=False)]


class Alignment(BaseModel):
    model_config = ConfigDict(extra="ignore")  # alignment.json also records tempo, models, warnings

    duration_seconds: Annotated[float, Field(gt=0, le=180)]
    phrases: Annotated[list[Cue], Field(min_length=1)]
    words: list[Cue] = Field(default_factory=list)

    def verify_timeline(self, tolerance: float) -> None:
        for name, cues in (("phrase", self.phrases), ("word", self.words)):
            previous = 0.0
            for cue in cues:
                if not cue.text.strip() or not previous <= cue.start < cue.end:
                    raise ValueError(f"Invalid or overlapping {name} cue: {cue.text!r}")
                if cue.end > self.duration_seconds + tolerance:
                    raise ValueError(f"{name.title()} cue exceeds narration: {cue.text!r}")
                previous = cue.end


class VerifiedReel(BaseModel):
    width: Literal[720]
    height: Literal[1280]
    fps: Literal[30]
    video_codec: Literal["h264"]
    audio_codec: Literal["aac"]
    video_seconds: float
    audio_seconds: float
    narration_seconds: float
    phrase_cues: int
    word_cues: int


def verify(folder: Path) -> VerifiedReel:
    alignment = Alignment.model_validate_json((folder / "alignment.json").read_text(encoding="utf-8"))
    return verify_output(folder / "final.mp4", alignment, folder / "narration.wav")


def verify_output(video_path: Path, alignment: Alignment, narration_path: Path,
                  *, require_captions: bool = False) -> VerifiedReel:
    with wave.open(str(narration_path), "rb") as pcm:
        rate = pcm.getframerate()
        duration = pcm.getnframes() / rate
    alignment.verify_timeline(0.001)
    if abs(duration - alignment.duration_seconds) > 0.001:
        raise ValueError("Alignment duration disagrees with narration WAV")

    result = subprocess.run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
        str(video_path.resolve()),
    ], capture_output=True, check=True, text=True, timeout=20)
    metadata = json.loads(result.stdout)
    videos = [s for s in metadata["streams"] if s["codec_type"] == "video"]
    audios = [s for s in metadata["streams"] if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise ValueError("Expected one video stream and one narration stream")
    if require_captions and [s["codec_name"] for s in metadata["streams"] if s["codec_type"] == "subtitle"] != ["mov_text"]:
        raise ValueError("Expected one selectable caption stream in the MP4.")
    video, audio = videos[0], audios[0]
    if not {"mov", "mp4"}.issubset(metadata["format"]["format_name"].split(",")):
        raise ValueError("Final output is not in the MP4 container family")
    if Fraction(video["avg_frame_rate"]) != 30 or Fraction(video["r_frame_rate"]) != 30:
        raise ValueError("Expected 30 FPS")
    video_duration, audio_duration = float(video["duration"]), float(audio["duration"])
    for name, measured in (("Video", video_duration), ("Audio", audio_duration)):
        if not abs(measured - duration) <= 0.075:
            raise ValueError(f"{name} duration {measured:.3f}s disagrees with narration {duration:.3f}s")
    decoded = subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(video_path.resolve()), "-map", "0:a:0",
        "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", "-f", "s16le", "-",
    ], capture_output=True, check=True, timeout=20)
    pcm = array("h", decoded.stdout)
    if sys.byteorder != "little":
        pcm.byteswap()
    if not pcm or sum(sample * sample for sample in pcm) < len(pcm) * (32768 * 10 ** (-55 / 20)) ** 2:
        raise ValueError("The final MP4 narration is silent or below -55 dBFS RMS.")
    return VerifiedReel(
        width=video["width"], height=video["height"], fps=30,
        video_codec=video["codec_name"], audio_codec=audio["codec_name"],
        video_seconds=video_duration, audio_seconds=audio_duration, narration_seconds=duration,
        phrase_cues=len(alignment.phrases), word_cues=len(alignment.words),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder containing narration.wav and alignment.json (and final.mp4)")
    parser.add_argument("--video", type=Path, help="The MP4 to check (default: <folder>/final.mp4)")
    args = parser.parse_args()
    try:
        if args.video:
            alignment = Alignment.model_validate_json((args.folder / "alignment.json").read_text(encoding="utf-8"))
            result = verify_output(args.video, alignment, args.folder / "narration.wav", require_captions=True)
        else:
            result = verify(args.folder)
        print(result.model_dump_json(indent=2))
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"Reel verification failed: {error.stderr.strip()}\n")
    except (OSError, ValueError, KeyError, wave.Error, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Reel verification failed: {error}\n")


if __name__ == "__main__":
    main()
