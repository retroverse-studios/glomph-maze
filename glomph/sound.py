"""Terminal beep-based sound effects.

Uses terminal bell and curses.beep/flash for audio feedback.
Optional: if the `simpleaudio` package is installed, plays short
synthesized tones for a richer experience.
"""

from __future__ import annotations

import contextlib
import curses
import importlib
import math
import struct
import wave
from io import BytesIO
from typing import Any

_sa: Any = None
with contextlib.suppress(ImportError):
    _sa = importlib.import_module("simpleaudio")


def _generate_tone(frequency: float, duration_ms: int, volume: float = 0.3) -> bytes:
    """Generate a raw PCM tone."""
    sample_rate = 22050
    num_samples = int(sample_rate * duration_ms / 1000)
    samples = []
    for i in range(num_samples):
        t = i / sample_rate
        # Simple sine with decay envelope
        envelope = max(0.0, 1.0 - (i / num_samples) * 0.5)
        value = volume * envelope * math.sin(2 * math.pi * frequency * t)
        samples.append(int(value * 32767))

    buf = BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


# Events worth a terminal beep when no audio backend is available.
_BEEP_EVENTS = {"pellet", "eat_ghost", "fruit", "death", "won", "extra_life", "start"}


class SoundEngine:
    """Manages game sound effects.

    With the optional `simpleaudio` backend, events play synthesized
    tones; without it, notable events fall back to the terminal beep.
    """

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._cache: dict[str, Any] = {}

    def play(self, event: str) -> None:
        """Play a sound for a game event (event names may carry `:data`)."""
        if not self.enabled:
            return
        name = event.split(":", 1)[0]
        if _sa is None:
            if name in _BEEP_EVENTS:
                self.beep()
            return

        if name not in self._cache:
            tone = self._get_tone(name)
            if tone is None:
                return
            try:
                self._cache[name] = _sa.WaveObject.from_wave_file(BytesIO(tone))
            except Exception:
                return

        with contextlib.suppress(Exception):
            self._cache[name].play()

    def beep(self) -> None:
        """Simple terminal beep fallback."""
        with contextlib.suppress(curses.error):
            curses.beep()

    def _get_tone(self, event: str) -> bytes | None:
        """Get tone parameters for an event."""
        tones: dict[str, tuple[float, int]] = {
            "dot": (880, 30),
            "pellet": (440, 100),
            "eat_ghost": (660, 80),
            "fruit": (784, 120),
            "death": (220, 300),
            "won": (880, 200),
            "extra_life": (1047, 150),
            "start": (523, 100),
        }
        params = tones.get(event)
        if params:
            return _generate_tone(params[0], params[1])
        return None
