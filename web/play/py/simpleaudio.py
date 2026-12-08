"""A stand-in for simpleaudio in the browser.

Glomph's sound engine makes short WAV tones and plays them through
simpleaudio. Here the WAV bytes go to the page, which plays them with
the Web Audio API.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# The page sets this to a function that plays WAV bytes.
play_hook: Callable[[bytes], None] | None = None


class WaveObject:
    def __init__(self, data: bytes) -> None:
        self.data = data

    @classmethod
    def from_wave_file(cls, source: Any) -> WaveObject:
        return cls(source.read() if hasattr(source, "read") else open(source, "rb").read())

    def play(self) -> None:
        if play_hook:
            play_hook(self.data)
