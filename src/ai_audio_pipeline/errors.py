"""Typed error hierarchy and secret redaction for ai-audio-pipeline."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable

_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{20,}")


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Strip Google/Gemini API keys and known secret tokens from error text."""
    result = _KEY_PATTERN.sub("***REDACTED***", text)
    candidates: list[str] = []
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(env_name, "")
        if val:
            candidates.append(val)
    for item in extra_secrets:
        if item:
            candidates.append(item)
    for secret in sorted(set(candidates), key=len, reverse=True):
        if len(secret) >= 4:
            result = result.replace(secret, "***REDACTED***")
    return result


class AudioPipelineError(Exception):
    """Base error for all pipeline failures with structured code and details."""

    code: str = "PIPELINE_ERROR"

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        safe_msg = redact_secrets(message)
        super().__init__(safe_msg)
        self.message = safe_msg
        self.details: dict[str, object] = dict(details) if details else {}


class ValidationError(AudioPipelineError):
    """Raised when request fields, identifiers, or routing rules fail validation."""

    code: str = "VALIDATION_ERROR"

    def __init__(
        self,
        message: str,
        *,
        field: str = "",
        details: dict[str, object] | None = None,
    ) -> None:
        merged = dict(details) if details else {}
        if field:
            merged.setdefault("field", field)
        super().__init__(message, details=merged)
        self.field = field


class PathBoundaryError(AudioPipelineError):
    """Raised when a path escapes project_root or violates trust boundaries."""

    code: str = "PATH_BOUNDARY_ERROR"

    def __init__(
        self,
        message: str,
        *,
        path: str = "",
        details: dict[str, object] | None = None,
    ) -> None:
        merged = dict(details) if details else {}
        if path:
            merged.setdefault("path", redact_secrets(path))
        super().__init__(message, details=merged)
        self.path = redact_secrets(path)


class BackendUnavailableError(AudioPipelineError):
    """Raised when the audio generation backend or credentials are unavailable."""

    code: str = "BACKEND_UNAVAILABLE"


class BackendTimeoutError(AudioPipelineError):
    """Raised when a backend API call exceeds its configured deadline."""

    code: str = "BACKEND_TIMEOUT"


class BackendResponseError(AudioPipelineError):
    """Raised when a backend or audio payload is malformed or corrupt."""

    code: str = "BACKEND_RESPONSE_ERROR"


class StemSyncError(AudioPipelineError):
    """Raised when stems fail sample-rate, format, or frame-count alignment."""

    code: str = "STEM_SYNC_ERROR"


class CrossfadeError(AudioPipelineError):
    """Raised when FFmpeg loop-point crossfading fails or times out."""

    code: str = "CROSSFADE_ERROR"


class GodotIntegrationError(AudioPipelineError):
    """Raised when Godot project config or asset wiring fails."""

    code: str = "GODOT_INTEGRATION_ERROR"


class AudioPlaybackUnavailableError(AudioPipelineError):
    """Raised when live audio playback is requested without an available device."""

    code: str = "PLAYBACK_UNAVAILABLE"


EXIT_CODES: dict[str, int] = {
    AudioPipelineError.code: 1,
    ValidationError.code: 2,
    PathBoundaryError.code: 3,
    BackendUnavailableError.code: 4,
    BackendTimeoutError.code: 5,
    BackendResponseError.code: 6,
    StemSyncError.code: 7,
    CrossfadeError.code: 8,
    GodotIntegrationError.code: 9,
    AudioPlaybackUnavailableError.code: 10,
}
