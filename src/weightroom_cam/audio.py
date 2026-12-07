"""Audio cues: the Depth Cue and the Short Rep tone.

Cues play from the Python process, not the browser, to keep latency low.
"""

from __future__ import annotations

import io
import sys
import tempfile
import wave
from enum import Enum
from pathlib import Path
from typing import Protocol

import numpy as np


class Cue(Enum):
    DEPTH_REACHED = "depth_reached"
    SHORT_REP = "short_rep"


class AudioSink(Protocol):
    def play(self, cue: Cue) -> None:
        """Start playing `cue` and return immediately."""
        ...


class RecordingSink:
    """Remembers what it was asked to play. For tests and dry runs."""

    def __init__(self) -> None:
        self.played: list[Cue] = []

    def play(self, cue: Cue) -> None:
        self.played.append(cue)


class TerminalSink:
    """Fallback where no sound backend exists (e.g. WSL): terminal bell plus text."""

    def play(self, cue: Cue) -> None:
        label = "DEPTH" if cue is Cue.DEPTH_REACHED else "SHORT REP"
        print(f"\a[{label}]", flush=True)


class WinsoundSink:
    """Plays cues asynchronously with the Windows standard library."""

    def __init__(self) -> None:
        import winsound

        self._winsound = winsound
        folder = Path(tempfile.mkdtemp(prefix="weightroom-cam-"))
        self._files = {}
        for cue in Cue:
            path = folder / f"{cue.value}.wav"
            path.write_bytes(cue_wav(cue))
            self._files[cue] = str(path)

    def play(self, cue: Cue) -> None:
        # winsound can't play from memory asynchronously, hence the temp files.
        self._winsound.PlaySound(self._files[cue], self._winsound.SND_FILENAME | self._winsound.SND_ASYNC)


def default_sink() -> AudioSink:
    return WinsoundSink() if sys.platform == "win32" else TerminalSink()


def cue_wav(cue: Cue, rate: int = 44100) -> bytes:
    """The cue's sound as WAV bytes.

    Depth reached: a short, high, clean tone ("good, stand up").
    Short Rep: a longer, low, harsh buzz.
    """
    if cue is Cue.DEPTH_REACHED:
        samples = _tone(1400.0, 0.15, rate, square=False)
    else:
        samples = _tone(170.0, 0.4, rate, square=True)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((samples * 0.6 * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def _tone(freq: float, seconds: float, rate: int, *, square: bool) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    wave_ = np.sin(2 * np.pi * freq * t)
    if square:
        wave_ = np.sign(wave_) * 0.5
    # 5 ms fade in and out, so the cue doesn't click.
    fade = np.minimum(1.0, np.minimum(t, seconds - t) / 0.005)
    return wave_ * fade
