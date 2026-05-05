"""Audio utilities — pure stdlib, no ffmpeg.

We probe WAV duration from the header and concatenate same-format WAVs
by appending PCM frames into a single output file. MP3 concatenation
appends raw byte streams: this works for Edge TTS output (encoder /
bitrate are stable across calls) but is not guaranteed for arbitrary
MP3 sources — that's why our pipeline prefers WAV when the user wants
a single concatenated narration.
"""
from __future__ import annotations

import wave
from pathlib import Path
from typing import Iterable


def probe_duration(path: Path) -> float | None:
    """Return audio duration in seconds. Best-effort.

    WAV: read header.
    MP3: returns None — we don't ship a parser. Provider-reported
    duration is preferred for MP3.
    """
    suffix = path.suffix.lower()
    if suffix == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                frames = w.getnframes()
                rate = w.getframerate()
                return frames / rate if rate else None
        except (wave.Error, EOFError, FileNotFoundError):
            return None
    return None


def concat_wavs(inputs: Iterable[Path], output: Path) -> Path:
    """Concatenate WAV files into one. All inputs must share format params.

    Raises ``ValueError`` if formats differ — caller can fall back to
    "keep per-scene only".
    """
    inputs = [Path(p) for p in inputs]
    if not inputs:
        raise ValueError("concat_wavs needs at least one input")

    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")

    with wave.open(str(inputs[0]), "rb") as first:
        n_channels = first.getnchannels()
        sample_width = first.getsampwidth()
        frame_rate = first.getframerate()

    with wave.open(str(tmp), "wb") as out:
        out.setnchannels(n_channels)
        out.setsampwidth(sample_width)
        out.setframerate(frame_rate)
        for p in inputs:
            with wave.open(str(p), "rb") as r:
                if (
                    r.getnchannels() != n_channels
                    or r.getsampwidth() != sample_width
                    or r.getframerate() != frame_rate
                ):
                    tmp.unlink(missing_ok=True)
                    raise ValueError(
                        f"WAV format mismatch in {p}: "
                        f"{(r.getnchannels(), r.getsampwidth(), r.getframerate())} != "
                        f"{(n_channels, sample_width, frame_rate)}"
                    )
                out.writeframes(r.readframes(r.getnframes()))

    if output.exists():
        output.unlink()
    tmp.rename(output)
    return output


def concat_raw_bytes(inputs: Iterable[Path], output: Path) -> Path:
    """Append raw bytes of every input into ``output``. Use only for
    same-codec/same-encoder MP3 streams (e.g. Edge TTS output)."""
    inputs = [Path(p) for p in inputs]
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")
    with tmp.open("wb") as out:
        for p in inputs:
            out.write(p.read_bytes())
    if output.exists():
        output.unlink()
    tmp.rename(output)
    return output
