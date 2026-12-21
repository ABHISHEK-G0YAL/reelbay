"""Render one continuous UK English take and align captions to its final WAV."""

import sys as _sys, pathlib as _pathlib  # noqa: E401
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import _env  # noqa: E402,F401  (restart under the reelbay Python env if one is set up)

import argparse
from collections.abc import Callable
from html import escape
import json
import logging
from math import ceil
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Annotated
import wave

from pydantic import BaseModel, Field, StringConstraints

from narration_policy import DEFAULT_TEMPO, MAX_NARRATION_SECONDS, MAX_TEMPO, WARNING_SECONDS
sys.path.insert(0, str(Path(__file__).resolve().parent))  # bundled helpers
from jsonio import save_json  # noqa: E402
from verify_media import Alignment, Cue


VOICE_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-4bit"
VOICE_REVISION = "5c390979e4b93af5f2932f90742ca99c7dd04687"
ALIGNER_MODEL = "mlx-community/Qwen3-ForcedAligner-0.6B-8bit"
ALIGNER_REVISION = "0e1a68e91d815300c7c9754b2a7639378b23db15"
VOICE_DIRECTION = (
    "An adult woman speaking native British English with a contemporary, understated southern English accent. "
    "Relaxed rather than formal. Clear midrange, warm and lively without sounding like a presenter. Explain this to "
    "one curious friend at a brisk, natural pace. Ask the opening question with genuine curiosity. Keep the "
    "explanation moving with clearly articulated words; give the key idea a small moment of recognition, "
    "then land the final sentence naturally. No theatrical pauses or exaggerated emphasis."
)
MIN_TOKEN_BUDGET = 2048
Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=165)]


class Script(BaseModel):
    phrases: Annotated[list[Phrase], Field(min_length=1, max_length=32)]


class Reel(BaseModel):
    script: Script
    target_seconds: tuple[
        Annotated[int, Field(gt=0, le=MAX_NARRATION_SECONDS)],
        Annotated[int, Field(gt=0, le=MAX_NARRATION_SECONDS)],
    ]


def model_snapshot(model: str, revision: str) -> Path:
    try:
        from huggingface_hub import snapshot_download
    except ImportError as error:
        raise RuntimeError("Install the optional audio requirements before generating narration.") from error
    return Path(snapshot_download(
        model, revision=revision, token=False, allow_patterns=["*.json", "*.safetensors", "*.txt"],
    ))


def qwen_voice(text: str, max_seconds: int, tempo: float) -> tuple[int, bytes]:
    try:
        import mlx.core as mx
        from mlx_audio.tts.utils import load_model
        import numpy as np
    except ImportError as error:
        raise RuntimeError("Install the optional audio requirements before generating narration.") from error

    model = load_model(model_snapshot(VOICE_MODEL, VOICE_REVISION))
    mx.random.seed(9317)
    tokens_per_second = model.sample_rate / model.speech_tokenizer.decode_upsample_rate
    budget = max(MIN_TOKEN_BUDGET, ceil(max_seconds * max(tempo, 1) * tokens_per_second) + 1)
    takes = list(model.generate_voice_design(
        text=text, language="English", instruct=VOICE_DIRECTION, max_tokens=budget, stream=False,
    ))
    if len(takes) != 1:
        raise ValueError(f"Expected one complete Qwen narration take; received {len(takes)}.")
    take = takes[0]
    if take.token_count >= budget:
        raise ValueError(f"Qwen reached the {budget}-token narration limit without completing the full take.")
    samples = np.asarray(take.audio, dtype=np.float32)
    if (samples.shape != (take.samples,) or not np.isfinite(samples).all()
            or not np.any(np.abs(samples) > 0.001)):
        raise ValueError("Qwen returned invalid or silent narration.")
    pcm = np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2")
    return take.sample_rate, pcm.tobytes()


def qwen_align(wav: Path, phrases: list[str]) -> tuple[list[Cue], list[Cue]]:
    """Return one cue per phrase and one cue per aligned word, in narration order."""
    from mlx_audio.stt.models.qwen3_forced_aligner import ForcedAlignResult
    from mlx_audio.stt.utils import load_model

    model = load_model(model_snapshot(ALIGNER_MODEL, ALIGNER_REVISION))
    result = model.generate(audio=str(wav), text=" ".join(phrases), language="English")
    if not isinstance(result, ForcedAlignResult):
        raise ValueError("Expected one alignment result for the narration.")
    offset = 0
    cues = []
    words = []
    for phrase in phrases:
        expected = model.aligner_processor.tokenize_space_lang(phrase)
        items = result.items[offset:offset + len(expected)]
        if not expected or [item.text for item in items] != expected:
            raise ValueError(f"Alignment did not cover the planned phrase: {phrase!r}")
        cues.append(Cue(text=phrase, start=items[0].start_time, end=items[-1].end_time))
        for item in items:
            # Forced-alignment word edges can touch or overlap; keep the word timeline monotonic.
            start = max(item.start_time, words[-1].end if words else 0.0)
            words.append(Cue(text=item.text, start=start, end=max(item.end_time, start + 0.001)))
        offset += len(items)
    if offset != len(result.items):
        raise ValueError("Alignment returned extra words outside the planned narration.")
    return cues, words


def timestamp(seconds: float) -> str:
    total_seconds, ms = divmod(round(seconds * 1000), 1000)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{ms:03}"


def write_captions(path: Path, cues: list[Cue]) -> None:
    captions = ["WEBVTT", ""]
    for cue in cues:
        captions.extend((f"{timestamp(cue.start)} --> {timestamp(cue.end)}", escape(cue.text, quote=False), ""))
    path.write_text("\n".join(captions) + "\n", encoding="utf-8")


def write_narration(output: Path, reel: Reel, *, tempo: float | None = None,
                    synthesize: Callable[[str], tuple[int, bytes]] | None = None,
                    align: Callable[[Path, list[str]], list[Cue] | tuple[list[Cue], list[Cue]]] = qwen_align) -> float:
    low, high = reel.target_seconds
    if not 0 < low <= high:
        raise ValueError("Expected an ascending positive narration target.")
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    multiplier = DEFAULT_TEMPO if tempo is None else tempo
    if not 0.5 <= multiplier <= MAX_TEMPO:
        raise ValueError(f"Narration tempo must be between 0.5 and {MAX_TEMPO}.")
    phrases = [" ".join(phrase.split()) for phrase in reel.script.phrases]
    text = " ".join(phrases)
    # Room for twice the planned maximum, so only a take that never ends can reach the token limit.
    rate, pcm = qwen_voice(text, 2 * MAX_NARRATION_SECONDS, MAX_TEMPO) if synthesize is None else synthesize(text)
    if rate <= 0 or not pcm or len(pcm) % 2:
        raise ValueError("Expected one non-empty mono 16-bit PCM narration take.")
    native_duration = len(pcm) / (2 * rate)
    if tempo is None and native_duration / multiplier > MAX_NARRATION_SECONDS:
        # Leave room for FFmpeg's sample rounding at the duration boundary.
        multiplier = min(MAX_TEMPO, native_duration / (MAX_NARRATION_SECONDS * 0.99))
        logging.warning("Native narration is %.2fs; adjusting the whole take to %.3fx (maximum %ss).",
                        native_duration, multiplier, MAX_NARRATION_SECONDS)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".narration-", dir=output.parent) as directory:
        staged = Path(directory) / "reel"
        staged.mkdir()
        final_wav = staged / "narration.wav"
        raw_wav = final_wav if multiplier == 1 else Path(directory) / "raw.wav"
        with wave.open(str(raw_wav), "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            wav.writeframes(pcm)
        if multiplier != 1:
            subprocess.run([
                "ffmpeg", "-v", "error", "-nostdin", "-i", str(raw_wav), "-af", f"atempo={multiplier}",
                "-c:a", "pcm_s16le", str(final_wav),
            ], check=True, capture_output=True, text=True, timeout=30)
        with wave.open(str(final_wav), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
        if tempo is None and duration < low <= native_duration <= high:
            logging.warning("Default %.1fx tempo ran short (%.2fs); using the native %.2fs take.",
                            multiplier, duration, native_duration)
            raw_wav.replace(final_wav)
            duration = native_duration
        # Length was planned and reviewed with the script, so the measured take always passes; outliers are noted.
        warnings = []
        if duration > MAX_NARRATION_SECONDS:
            warnings.append(f"Narration is {duration:.2f}s at {multiplier:.2f}x, above the {MAX_NARRATION_SECONDS}s "
                            "limit; delivered as spoken.")
        elif duration > WARNING_SECONDS:
            warnings.append(f"Narration is {duration:.2f}s, above the {WARNING_SECONDS}s warning threshold.")
        if duration < low:
            warnings.append(f"Narration is {duration:.2f}s, below the planned {low}–{high}s; delivered as spoken.")
        for warning in warnings:
            logging.warning(warning)
        aligned = align(final_wav, phrases)
        cues, words = aligned if isinstance(aligned, tuple) else (aligned, [])
        if [cue.text for cue in cues] != phrases:
            raise ValueError("Expected one aligned cue per planned phrase, in script order.")
        previous = 0.0
        for cue in cues:
            if not previous <= cue.start < cue.end <= duration or timestamp(cue.start) == timestamp(cue.end):
                raise ValueError(f"Invalid or overlapping caption cue for {cue.text!r}.")
            previous = cue.end
        save_json(staged / "alignment.json", {
            "duration_seconds": duration,
            "tempo": multiplier,
            "phrases": [cue.model_dump() for cue in cues],
            "words": [word.model_dump() for word in words],
            **({"voice_model": VOICE_MODEL} if synthesize is None else {}),
            **({"aligner_model": ALIGNER_MODEL} if align is qwen_align else {}),
            **({"warnings": warnings} if warnings else {}),
        })
        write_captions(staged / "captions.vtt", cues)
        staged.rename(output)
    return duration


def backfill_words(folder: Path, align: Callable[[Path, list[str]], tuple[list[Cue], list[Cue]]] = qwen_align) -> int:
    """Add word timings to a narration saved before words were persisted; phrase cues stay unchanged."""
    path = folder / "alignment.json"
    timeline = json.loads(path.read_text(encoding="utf-8"))
    if timeline.get("words"):
        return len(timeline["words"])
    _, words = align(folder / "narration.wav", [phrase["text"] for phrase in timeline["phrases"]])
    Alignment.model_construct(duration_seconds=timeline["duration_seconds"], words=words,
                              phrases=[Cue.model_validate(cue) for cue in timeline["phrases"]]).verify_timeline(0.05)
    timeline["words"] = [word.model_dump() for word in words]
    save_json(path, timeline)
    return len(words)


def main() -> None:
    if sys.argv[1:2] == ["--backfill-words"] and len(sys.argv) == 3:
        try:
            print(f"{backfill_words(Path(sys.argv[2]))} aligned words")
        except (OSError, ValueError, RuntimeError) as error:
            sys.exit(f"Word alignment failed: {error}")
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="script.json for one reel, or plan.json (pick one with --reel)")
    parser.add_argument("output", type=Path, help="New output directory for WAV, captions and timeline")
    parser.add_argument("--reel", type=int, default=1, help="One-based reel number in the plan")
    parser.add_argument("--tempo", type=float, help=f"Whole-take multiplier (default tries {DEFAULT_TEMPO}x; 1 is native)")
    args = parser.parse_args()
    try:
        payload = json.loads(args.plan.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Expected a reel object or a reel plan.")
        reels = payload.get("reels", [payload])
        if not isinstance(reels, list) or not 1 <= args.reel <= len(reels):
            raise ValueError("Reel number is outside the plan.")
        reel = Reel.model_validate(reels[args.reel - 1])
        seconds = write_narration(args.output, reel, tempo=args.tempo)
        print(f"{args.output}: {seconds:.2f}s, {len(reel.script.phrases)} aligned phrase cues (one UK English take).")
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"FFmpeg tempo adjustment failed: {error.stderr.strip()}\n")
    except (OSError, ValueError, RuntimeError, wave.Error, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Narration failed: {error}\n")


if __name__ == "__main__":
    main()
