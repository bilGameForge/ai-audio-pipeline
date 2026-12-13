"""Backend and driver protocols for ai-audio-pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class LyriaBackend(Protocol):
    """Protocol for Lyria batch and realtime audio generation backends."""

    async def generate_music_bytes(
        self,
        *,
        model: str,
        prompt: str,
        audio_format: str,
        duration_seconds: float,
        image_paths: list[Path],
        timeout_seconds: float,
    ) -> bytes:
        """Generate a complete WAV or MP3 track."""

    async def stream_realtime_pcm(
        self,
        *,
        model: str,
        prompt: str,
        bpm: int,
        duration_seconds: float,
        mute_drums: bool,
        mute_bass: bool,
        timeout_seconds: float,
    ) -> bytes:
        """Return raw 48 kHz, 16-bit signed LE, stereo PCM bytes."""


class MoodExtractor(Protocol):
    """Protocol for converting concept art / screenshots into a style descriptor."""

    async def extract_mood(self, image_paths: list[Path], timeout_seconds: float) -> str:
        """Return concise musical mood/style descriptor for image_paths."""


class LiveAudioPlayer(Protocol):
    """Protocol for optional live audio auditioning."""

    def play_pcm(
        self,
        pcm_bytes: bytes,
        sample_rate: int,
        channels: int,
        sample_width: int,
    ) -> None:
        """Play raw PCM audio or raise AudioPlaybackUnavailableError."""


class FFmpegRunner(Protocol):
    """Protocol for running FFmpeg without shell expansion."""

    def run(self, argv: list[str], timeout_seconds: float) -> tuple[int, str, str]:
        """Execute argv and return (returncode, stdout, stderr)."""
