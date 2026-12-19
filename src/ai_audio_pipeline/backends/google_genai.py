"""Google GenAI (Lyria) backend for batch music generation and realtime PCM streaming."""

from __future__ import annotations

import asyncio
import os
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from ai_audio_pipeline.errors import (
    AudioPipelineError,
    BackendResponseError,
    BackendTimeoutError,
    BackendUnavailableError,
    redact_secrets,
)

MAX_PCM_BYTES = 200 * 1024 * 1024  # 200 MiB memory cap for realtime PCM streams
_REALTIME_SAMPLE_RATE = 48000
_BYTES_PER_FRAME = 4  # 16-bit stereo

_IMAGE_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


_CREDENTIAL_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "gemini_api_key", "google_api_key")


def default_credentials_path() -> Path:
    """Resolve the default TOML credentials path for Lyria/Gemini API keys."""
    override = os.environ.get("AI_AUDIO_CREDENTIALS_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "audio-build" / "credentials.toml"
    return Path.home() / ".config" / "audio-build" / "credentials.toml"


def _extract_key_from_mapping(data: dict[str, Any]) -> str | None:
    for key in _CREDENTIAL_KEYS:
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for section in ("gemini", "google"):
        nested = data.get(section)
        if isinstance(nested, dict):
            for key in _CREDENTIAL_KEYS:
                val = nested.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    return None


def read_api_key(*, credentials_path: Path | None = None) -> str:
    """Lazily read GEMINI_API_KEY or GOOGLE_API_KEY from env or credentials.toml."""
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        value = os.environ.get(env_name, "").strip()
        if value:
            return value

    cred_path = credentials_path if credentials_path is not None else default_credentials_path()
    if cred_path.is_file():
        try:
            raw_text = cred_path.read_text(encoding="utf-8")
            parsed = tomllib.loads(raw_text)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise BackendUnavailableError(
                f"Failed to read credentials file {cred_path.name}"
            ) from exc
        if isinstance(parsed, dict):
            found = _extract_key_from_mapping(parsed)
            if found:
                return found

    raise BackendUnavailableError(
        "Missing GEMINI_API_KEY or GOOGLE_API_KEY in environment or "
        "~/.config/audio-build/credentials.toml"
    )


def image_mime_type(path: Path) -> str:
    """Return MIME type for a validated image extension."""
    return _IMAGE_MIME_TYPES.get(path.suffix.lower(), "application/octet-stream")


def translate_sdk_error(exc: Exception, api_key: str) -> AudioPipelineError:
    """Wrap SDK/network exceptions into typed pipeline errors with secret redaction."""
    safe_detail = redact_secrets(str(exc), [api_key])
    if isinstance(exc, (OSError, ConnectionError)):
        return BackendUnavailableError(f"Lyria backend network error: {safe_detail}")
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", 0) or 0
        if code in (401, 403, 429) or code >= 500:
            return BackendUnavailableError(f"Lyria backend unavailable ({code}): {safe_detail}")
        return BackendResponseError(f"Lyria backend API error ({code}): {safe_detail}")
    return BackendResponseError(f"Lyria backend failed: {safe_detail}")


def _extract_audio_bytes(response: object) -> bytes:
    """Extract inline audio bytes from a GenerateContentResponse-like object."""
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            data = getattr(inline, "data", None) if inline is not None else None
            if isinstance(data, (bytes, bytearray)) and len(data) > 0:
                return bytes(data)
    raise BackendResponseError("Lyria backend returned no audio bytes")


class GoogleGenAILyriaBackend:
    """Production Lyria backend powered by google.genai.Client."""

    def __init__(self, *, client_factory: Callable[[str], Any] | None = None) -> None:
        self._client_factory = client_factory

    def _build_client(self, api_key: str, *, api_version: str | None = None) -> Any:
        if self._client_factory is not None:
            return self._client_factory(api_key)
        if api_version is not None:
            return genai.Client(api_key=api_key, http_options={"api_version": api_version})
        return genai.Client(api_key=api_key)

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
        """Generate a complete WAV or MP3 track via aio.models.generate_content."""
        api_key = read_api_key()

        contents: list[Any] = [prompt]
        for img_path in image_paths:
            try:
                raw_bytes = img_path.read_bytes()
            except OSError as exc:
                raise BackendResponseError(
                    redact_secrets(f"Failed to read mood image: {exc}", [api_key])
                ) from exc
            contents.append(
                types.Part.from_bytes(data=raw_bytes, mime_type=image_mime_type(img_path))
            )

        # Both generate_content Lyria models and realtime streams are served on v1alpha.
        client = self._build_client(api_key, api_version="v1alpha")
        # Gemini/Lyria GenerateContentRequest rejects audio/* in response_mime_type.
        config = types.GenerateContentConfig(response_modalities=["AUDIO"])

        async def _call() -> bytes:
            response = await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
            return _extract_audio_bytes(response)

        try:
            return await asyncio.wait_for(_call(), timeout=timeout_seconds)
        except TimeoutError as exc:
            raise BackendTimeoutError(
                redact_secrets(
                    f"Lyria generate_music timed out after {timeout_seconds}s",
                    [api_key],
                )
            ) from exc
        except AudioPipelineError:
            raise
        except Exception as exc:
            raise translate_sdk_error(exc, api_key) from exc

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
        """Disabled: models/lyria-realtime-exp was retired by Google on 2026-12-15."""
        _ = (model, prompt, bpm, duration_seconds, mute_drums, mute_bass, timeout_seconds)
        raise BackendUnavailableError(
            "Live realtime streaming via models/lyria-realtime-exp is disabled: "
            "Google retired BidiGenerateMusic / live.music.connect on 2026-12-15 with "
            "no direct replacement. Use --fake (or AI_AUDIO_BACKEND=fake) for offline "
            "workflows until a replacement backend is selected."
        )
        # --- Disabled 2026-12-15: models/lyria-realtime-exp retired ---
        # api_key = read_api_key()
        # target_bytes = min(
        #     round(duration_seconds * _REALTIME_SAMPLE_RATE) * _BYTES_PER_FRAME,
        #     MAX_PCM_BYTES,
        # )
        # client = self._build_client(api_key, api_version="v1alpha")
        #
        # async def _stream() -> bytes:
        #     buf = bytearray()
        #     async with client.aio.live.music.connect(model=model) as session:
        #         await session.set_weighted_prompts(
        #             prompts=[types.WeightedPrompt(text=prompt, weight=1.0)]
        #         )
        #         await session.set_music_generation_config(
        #             config=types.LiveMusicGenerationConfig(
        #                 bpm=bpm,
        #                 mute_drums=mute_drums,
        #                 mute_bass=mute_bass,
        #             )
        #         )
        #         await session.play()
        #         async for message in session.receive():
        #             server_content = getattr(message, "server_content", None)
        #             chunks = (
        #                 getattr(server_content, "audio_chunks", None)
        #                 if server_content is not None
        #                 else None
        #             )
        #             if not chunks:
        #                 continue
        #             for chunk in chunks:
        #                 data = getattr(chunk, "data", None)
        #                 if isinstance(data, (bytes, bytearray)) and data:
        #                     remaining = target_bytes - len(buf)
        #                     if remaining <= 0:
        #                         break
        #                     buf.extend(data[:remaining])
        #             if len(buf) >= target_bytes:
        #                 break
        #
        #         stop_fn = getattr(session, "stop", None)
        #         if stop_fn is not None:
        #             await stop_fn()
        #
        #     if not buf:
        #         raise BackendResponseError("Lyria realtime stream returned no PCM audio")
        #     return bytes(buf)
        #
        # try:
        #     return await asyncio.wait_for(_stream(), timeout=timeout_seconds)
        # except TimeoutError as exc:
        #     raise BackendTimeoutError(
        #         redact_secrets(
        #             f"Lyria realtime stream timed out after {timeout_seconds}s",
        #             [api_key],
        #         )
        #     ) from exc
        # except AudioPipelineError:
        #     raise
        # except Exception as exc:
        #     raise translate_sdk_error(exc, api_key) from exc
