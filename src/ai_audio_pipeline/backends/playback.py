"""Live PCM audio playback drivers."""

from __future__ import annotations

from ai_audio_pipeline.errors import AudioPlaybackUnavailableError


class NullLiveAudioPlayer:
    """Default headless audio player raising AudioPlaybackUnavailableError."""

    def play_pcm(
        self,
        pcm_bytes: bytes,
        sample_rate: int,
        channels: int,
        sample_width: int,
    ) -> None:
        """Reject live playback when no audio output device is configured."""
        _ = (pcm_bytes, sample_rate, channels, sample_width)
        raise AudioPlaybackUnavailableError("No live audio playback device configured")


class RecordingLiveAudioPlayer:
    """Test double recording (byte_len, sample_rate, channels, sample_width) calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int, int]] = []

    def play_pcm(
        self,
        pcm_bytes: bytes,
        sample_rate: int,
        channels: int,
        sample_width: int,
    ) -> None:
        """Record playback metadata without touching hardware audio devices."""
        self.calls.append((len(pcm_bytes), sample_rate, channels, sample_width))
