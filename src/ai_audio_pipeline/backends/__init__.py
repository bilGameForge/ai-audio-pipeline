"""Backend protocols and concrete implementations for ai-audio-pipeline."""

from __future__ import annotations

from ai_audio_pipeline.backends.base import (
    FFmpegRunner,
    LiveAudioPlayer,
    LyriaBackend,
    MoodExtractor,
)
from ai_audio_pipeline.backends.fake import FakeLyriaBackend
from ai_audio_pipeline.backends.google_genai import (
    MAX_PCM_BYTES,
    GoogleGenAILyriaBackend,
    default_credentials_path,
)
from ai_audio_pipeline.backends.mood import FakeMoodExtractor, GoogleGenAIMoodExtractor
from ai_audio_pipeline.backends.playback import NullLiveAudioPlayer, RecordingLiveAudioPlayer

__all__ = [
    "MAX_PCM_BYTES",
    "FFmpegRunner",
    "FakeLyriaBackend",
    "FakeMoodExtractor",
    "GoogleGenAILyriaBackend",
    "GoogleGenAIMoodExtractor",
    "LiveAudioPlayer",
    "LyriaBackend",
    "MoodExtractor",
    "NullLiveAudioPlayer",
    "RecordingLiveAudioPlayer",
    "default_credentials_path",
]
