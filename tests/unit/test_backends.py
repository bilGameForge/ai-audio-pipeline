"""Unit tests for Lyria, mood extraction, and live playback backends."""

from __future__ import annotations

import asyncio
import io
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_audio_pipeline.backends import (
    MAX_PCM_BYTES,
    FakeLyriaBackend,
    FakeMoodExtractor,
    GoogleGenAILyriaBackend,
    GoogleGenAIMoodExtractor,
    NullLiveAudioPlayer,
    RecordingLiveAudioPlayer,
)
from ai_audio_pipeline.errors import (
    AudioPlaybackUnavailableError,
    BackendResponseError,
    BackendTimeoutError,
    BackendUnavailableError,
)


async def test_fake_backend_wav_determinism_and_sizing(tmp_path: Path) -> None:
    backend_a = FakeLyriaBackend()
    backend_b = FakeLyriaBackend()
    img = tmp_path / "cover.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")

    wav_a = await backend_a.generate_music_bytes(
        model="lyria-3.5",
        prompt="tactical stealth synth",
        audio_format="wav",
        duration_seconds=1.25,
        image_paths=[img],
        timeout_seconds=10.0,
    )
    wav_b = await backend_b.generate_music_bytes(
        model="lyria-3.5",
        prompt="tactical stealth synth",
        audio_format="wav",
        duration_seconds=1.25,
        image_paths=[img],
        timeout_seconds=10.0,
    )
    wav_other = await backend_b.generate_music_bytes(
        model="lyria-3.5",
        prompt="boss battle drums",
        audio_format="wav",
        duration_seconds=1.25,
        image_paths=[],
        timeout_seconds=10.0,
    )

    assert wav_a == wav_b
    assert wav_a != wav_other
    assert backend_a.call_count == 1
    assert backend_b.call_count == 2
    assert backend_a.calls[0]["method"] == "generate_music_bytes"

    with wave.open(io.BytesIO(wav_a), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 44100
        assert wf.getnframes() == round(1.25 * 44100)


async def test_fake_backend_mp3_generation() -> None:
    backend = FakeLyriaBackend()
    short_mp3 = await backend.generate_music_bytes(
        model="lyria-3.5",
        prompt="cave ambient",
        audio_format="mp3",
        duration_seconds=1.0,
        image_paths=[],
        timeout_seconds=10.0,
    )
    long_mp3 = await backend.generate_music_bytes(
        model="lyria-3.5",
        prompt="cave ambient",
        audio_format="mp3",
        duration_seconds=3.0,
        image_paths=[],
        timeout_seconds=10.0,
    )

    assert short_mp3.startswith(b"ID3")
    assert b"\xff\xfb" in short_mp3
    assert len(long_mp3) > len(short_mp3)


async def test_fake_backend_realtime_pcm_determinism_and_sizing() -> None:
    backend = FakeLyriaBackend()
    pcm_1 = await backend.stream_realtime_pcm(
        model="models/lyria-realtime-exp",
        prompt="combat percussion",
        bpm=128,
        duration_seconds=1.5,
        mute_drums=False,
        mute_bass=True,
        timeout_seconds=10.0,
    )
    pcm_2 = await backend.stream_realtime_pcm(
        model="models/lyria-realtime-exp",
        prompt="combat percussion",
        bpm=128,
        duration_seconds=1.5,
        mute_drums=False,
        mute_bass=True,
        timeout_seconds=10.0,
    )

    assert pcm_1 == pcm_2
    assert len(pcm_1) == round(1.5 * 48000) * 4
    assert backend.call_count == 2
    assert backend.calls[0]["bpm"] == 128
    assert backend.calls[0]["mute_bass"] is True


async def test_fake_backend_fault_injection() -> None:
    backend = FakeLyriaBackend(
        faults={
            0: BackendTimeoutError("timed out"),
            1: BackendUnavailableError("service down"),
            2: "corrupt_wav",
            3: "frame_drift",
            4: "corrupt_wav",
        }
    )

    with pytest.raises(BackendTimeoutError):
        await backend.generate_music_bytes(
            model="lyria-3.5",
            prompt="p",
            audio_format="wav",
            duration_seconds=1.0,
            image_paths=[],
            timeout_seconds=5.0,
        )

    with pytest.raises(BackendUnavailableError):
        await backend.stream_realtime_pcm(
            model="models/lyria-realtime-exp",
            prompt="p",
            bpm=120,
            duration_seconds=1.0,
            mute_drums=False,
            mute_bass=False,
            timeout_seconds=5.0,
        )

    corrupt_batch = await backend.generate_music_bytes(
        model="lyria-3.5",
        prompt="p",
        audio_format="wav",
        duration_seconds=1.0,
        image_paths=[],
        timeout_seconds=5.0,
    )
    assert corrupt_batch == b"CORRUPT"

    drifted_pcm = await backend.stream_realtime_pcm(
        model="models/lyria-realtime-exp",
        prompt="p",
        bpm=120,
        duration_seconds=1.0,
        mute_drums=False,
        mute_bass=False,
        timeout_seconds=5.0,
    )
    assert len(drifted_pcm) == round(1.0 * 48000) * 4 + 4

    truncated_pcm = await backend.stream_realtime_pcm(
        model="models/lyria-realtime-exp",
        prompt="p",
        bpm=120,
        duration_seconds=1.0,
        mute_drums=False,
        mute_bass=False,
        timeout_seconds=5.0,
    )
    assert truncated_pcm == b"\x00\x01\x02"


async def test_google_genai_missing_api_key(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("AI_AUDIO_CREDENTIALS_FILE", str(tmp_path / "no_creds.toml"))

    backend = GoogleGenAILyriaBackend()

    with pytest.raises(BackendUnavailableError):
        await backend.generate_music_bytes(
            model="lyria-3.5",
            prompt="ambient",
            audio_format="wav",
            duration_seconds=2.0,
            image_paths=[],
            timeout_seconds=5.0,
        )

    with pytest.raises(BackendUnavailableError):
        await backend.stream_realtime_pcm(
            model="models/lyria-realtime-exp",
            prompt="ambient",
            bpm=110,
            duration_seconds=2.0,
            mute_drums=False,
            mute_bass=False,
            timeout_seconds=5.0,
        )


async def test_google_genai_redacts_aiza_secret_in_sdk_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_key = "AIzaSyDummySecretKey1234567890abcdef"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    class FailingModels:
        async def generate_content(self, **kwargs: object) -> object:
            raise RuntimeError(f"upstream failed with key={fake_key}")

    class FailingClient:
        aio = SimpleNamespace(models=FailingModels())

    backend = GoogleGenAILyriaBackend(client_factory=lambda _key: FailingClient())

    with pytest.raises(BackendResponseError) as exc_info:
        await backend.generate_music_bytes(
            model="lyria-3.5",
            prompt="dungeon theme",
            audio_format="wav",
            duration_seconds=2.0,
            image_paths=[],
            timeout_seconds=5.0,
        )

    assert fake_key not in str(exc_info.value)
    assert fake_key not in exc_info.value.message
    assert "***REDACTED***" in exc_info.value.message


async def test_google_genai_generate_music_success_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "AIzaSyTestKey12345678901234567890")
    img = tmp_path / "art.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")

    captured: dict[str, object] = {}

    class GoodModels:
        async def generate_content(self, **kwargs: object) -> object:
            captured.update(kwargs)
            part = SimpleNamespace(inline_data=SimpleNamespace(data=b"RIFF....WAVE"))
            candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]))
            return SimpleNamespace(candidates=[candidate])

    class GoodClient:
        aio = SimpleNamespace(models=GoodModels())

    backend = GoogleGenAILyriaBackend(client_factory=lambda _key: GoodClient())
    result = await backend.generate_music_bytes(
        model="lyria-3.5",
        prompt="forest theme",
        audio_format="wav",
        duration_seconds=2.0,
        image_paths=[img],
        timeout_seconds=5.0,
    )
    assert result == b"RIFF....WAVE"
    assert captured["model"] == "lyria-3.5"
    config = captured["config"]
    assert getattr(config, "response_modalities", None) == ["AUDIO"]
    assert getattr(config, "response_mime_type", None) is None

    class SlowModels:
        async def generate_content(self, **kwargs: object) -> object:
            await asyncio.sleep(1.0)
            return None

    class SlowClient:
        aio = SimpleNamespace(models=SlowModels())

    slow_backend = GoogleGenAILyriaBackend(client_factory=lambda _key: SlowClient())
    with pytest.raises(BackendTimeoutError):
        await slow_backend.generate_music_bytes(
            model="lyria-3.5",
            prompt="forest theme",
            audio_format="wav",
            duration_seconds=2.0,
            image_paths=[],
            timeout_seconds=0.05,
        )


async def test_google_genai_realtime_stream_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestKey12345678901234567890")
    recorded: dict[str, object] = {}

    class FakeSession:
        async def set_weighted_prompts(self, prompts: list[object]) -> None:
            recorded["prompts"] = prompts

        async def set_music_generation_config(self, config: object) -> None:
            recorded["config"] = config

        async def play(self) -> None:
            recorded["played"] = True

        async def stop(self) -> None:
            recorded["stopped"] = True

        async def receive(self):  # type: ignore[no-untyped-def]
            # Yield more than 1s worth of 48kHz stereo PCM to test exact capping
            chunk_size = 48000 * 4
            for _ in range(3):
                yield SimpleNamespace(
                    server_content=SimpleNamespace(
                        audio_chunks=[SimpleNamespace(data=b"\x01\x02" * (chunk_size // 2))]
                    )
                )

    class FakeConnectCtx:
        async def __aenter__(self) -> FakeSession:
            return FakeSession()

        async def __aexit__(self, *args: object) -> None:
            return None

    class FakeLiveMusic:
        def connect(self, *, model: str) -> FakeConnectCtx:
            recorded["model"] = model
            return FakeConnectCtx()

    class FakeClient:
        aio = SimpleNamespace(live=SimpleNamespace(music=FakeLiveMusic()))

    backend = GoogleGenAILyriaBackend(client_factory=lambda _key: FakeClient())
    pcm = await backend.stream_realtime_pcm(
        model="models/lyria-realtime-exp",
        prompt="driving synth",
        bpm=130,
        duration_seconds=1.0,
        mute_drums=True,
        mute_bass=False,
        timeout_seconds=5.0,
    )

    assert MAX_PCM_BYTES == 200 * 1024 * 1024
    assert len(pcm) == 48000 * 4
    assert recorded["model"] == "models/lyria-realtime-exp"
    assert recorded["played"] is True
    assert recorded["stopped"] is True


async def test_fake_mood_extractor_sorted_filenames_no_path_leak(tmp_path: Path) -> None:
    secret_dir = tmp_path / "secret_user_workspace"
    secret_dir.mkdir()
    img_b = secret_dir / "cyberpunk_neon.png"
    img_a = secret_dir / "ambient_ruins.jpg"
    img_a.write_bytes(b"a")
    img_b.write_bytes(b"b")

    extractor = FakeMoodExtractor()
    mood_1 = await extractor.extract_mood([img_b, img_a], timeout_seconds=5.0)
    mood_2 = await extractor.extract_mood([img_a, img_b], timeout_seconds=5.0)

    assert mood_1 == mood_2
    assert mood_1
    assert "secret_user_workspace" not in mood_1
    assert "/" not in mood_1
    assert "\\" not in mood_1

    empty_mood = await extractor.extract_mood([], timeout_seconds=5.0)
    assert empty_mood


async def test_google_genai_mood_extractor_missing_key_and_redaction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("AI_AUDIO_CREDENTIALS_FILE", str(tmp_path / "no_creds.toml"))
    img = tmp_path / "scene.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")

    extractor = GoogleGenAIMoodExtractor()
    with pytest.raises(BackendUnavailableError):
        await extractor.extract_mood([img], timeout_seconds=5.0)

    fake_key = "AIzaSyMoodSecretKey1234567890abcdef"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)

    class FailingModels:
        async def generate_content(self, **kwargs: object) -> object:
            raise RuntimeError(f"auth failed with {fake_key}")

    class FailingClient:
        aio = SimpleNamespace(models=FailingModels())

    failing_extractor = GoogleGenAIMoodExtractor(client_factory=lambda _key: FailingClient())
    with pytest.raises(BackendResponseError) as exc_info:
        await failing_extractor.extract_mood([img], timeout_seconds=5.0)

    assert fake_key not in exc_info.value.message
    assert "***REDACTED***" in exc_info.value.message


def test_playback_players() -> None:
    null_player = NullLiveAudioPlayer()
    with pytest.raises(
        AudioPlaybackUnavailableError,
        match="No live audio playback device configured",
    ):
        null_player.play_pcm(b"\x00\x01\x02\x03", 48000, 2, 2)

    recorder = RecordingLiveAudioPlayer()
    recorder.play_pcm(b"\x00\x01\x02\x03\x04\x05\x06\x07", 48000, 2, 2)
    recorder.play_pcm(b"\x00\x01", 44100, 1, 2)
    assert recorder.calls == [(8, 48000, 2, 2), (2, 44100, 1, 2)]


async def test_google_genai_error_branches_and_mood_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from google.genai import errors as genai_errors

    from ai_audio_pipeline.backends.google_genai import translate_sdk_error

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestKey12345678901234567890")
    assert isinstance(translate_sdk_error(OSError("conn reset"), "k"), BackendUnavailableError)
    api_429 = genai_errors.APIError(429, {"error": {"message": "rate limit"}}, None)
    assert isinstance(translate_sdk_error(api_429, "k"), BackendUnavailableError)
    api_400 = genai_errors.APIError(400, {"error": {"message": "bad req"}}, None)
    assert isinstance(translate_sdk_error(api_400, "k"), BackendResponseError)

    # Empty audio candidates raises BackendResponseError
    class EmptyModels:
        async def generate_content(self, **kwargs: object) -> object:
            return SimpleNamespace(candidates=[])

    backend = GoogleGenAILyriaBackend(
        client_factory=lambda _k: SimpleNamespace(aio=SimpleNamespace(models=EmptyModels()))
    )
    with pytest.raises(BackendResponseError):
        await backend.generate_music_bytes(
            model="lyria-3-clip-preview",
            prompt="loop",
            audio_format="mp3",
            duration_seconds=2.0,
            image_paths=[],
            timeout_seconds=5.0,
        )

    # Missing image raises BackendResponseError
    with pytest.raises(BackendResponseError):
        await backend.generate_music_bytes(
            model="lyria-3.5",
            prompt="bgm",
            audio_format="wav",
            duration_seconds=2.0,
            image_paths=[tmp_path / "missing.png"],
            timeout_seconds=5.0,
        )

    # MoodExtractor success & empty response
    img = tmp_path / "concept.webp"
    img.write_bytes(b"RIFFWEBP")

    class MoodModels:
        def __init__(self, text: str) -> None:
            self._text = text

        async def generate_content(self, **kwargs: object) -> object:
            return SimpleNamespace(text=self._text)

    good_mood = GoogleGenAIMoodExtractor(
        client_factory=lambda _k: SimpleNamespace(
            aio=SimpleNamespace(models=MoodModels("dark neon synth"))
        )
    )
    assert await good_mood.extract_mood([img], timeout_seconds=5.0) == "dark neon synth"

    empty_mood = GoogleGenAIMoodExtractor(
        client_factory=lambda _k: SimpleNamespace(aio=SimpleNamespace(models=MoodModels("   ")))
    )
    with pytest.raises(BackendResponseError):
        await empty_mood.extract_mood([img], timeout_seconds=5.0)


async def test_google_genai_credentials_toml_resolution_and_redaction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from ai_audio_pipeline.backends.google_genai import default_credentials_path, read_api_key

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("AI_AUDIO_CREDENTIALS_FILE", raising=False)

    # XDG_CONFIG_HOME/audio-build/credentials.toml lookup
    xdg_dir = tmp_path / "xdg"
    cred_file = xdg_dir / "audio-build" / "credentials.toml"
    cred_file.parent.mkdir(parents=True)
    synth_key = "synth_token_0123456789abcdef0123456789abcdef012345678"
    assert len(synth_key) == 53
    cred_file.write_text(f'GEMINI_API_KEY = "{synth_key}"\n', encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    assert default_credentials_path() == cred_file
    assert read_api_key() == synth_key

    # Environment variable takes precedence over credentials.toml
    monkeypatch.setenv("GEMINI_API_KEY", "env_wins_key")
    assert read_api_key() == "env_wins_key"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # AI_AUDIO_CREDENTIALS_FILE override + [gemini] table fallback
    override_file = tmp_path / "custom_creds.toml"
    override_file.write_text('[gemini]\ngoogle_api_key = "nested_key_value"\n', encoding="utf-8")
    monkeypatch.setenv("AI_AUDIO_CREDENTIALS_FILE", str(override_file))
    assert default_credentials_path() == override_file
    assert read_api_key() == "nested_key_value"

    # Malformed TOML raises BackendUnavailableError without leaking raw file text
    override_file.write_text('GEMINI_API_KEY = "unclosed_secret_leak\n', encoding="utf-8")
    with pytest.raises(BackendUnavailableError) as bad_toml_exc:
        read_api_key()
    assert "unclosed_secret_leak" not in bad_toml_exc.value.message

    # Key loaded from credentials.toml is redacted when SDK throws an error
    monkeypatch.setenv("AI_AUDIO_CREDENTIALS_FILE", str(cred_file))

    class FailingModels:
        async def generate_content(self, **kwargs: object) -> object:
            raise RuntimeError(f"upstream failed with bearer={synth_key}")

    backend = GoogleGenAILyriaBackend(
        client_factory=lambda _k: SimpleNamespace(aio=SimpleNamespace(models=FailingModels()))
    )
    with pytest.raises(BackendResponseError) as sdk_exc:
        await backend.generate_music_bytes(
            model="lyria-3.5",
            prompt="boss",
            audio_format="wav",
            duration_seconds=2.0,
            image_paths=[],
            timeout_seconds=5.0,
        )
    assert synth_key not in sdk_exc.value.message
    assert "***REDACTED***" in sdk_exc.value.message

    mood_ext = GoogleGenAIMoodExtractor(
        client_factory=lambda _k: SimpleNamespace(aio=SimpleNamespace(models=FailingModels()))
    )
    img = tmp_path / "mood.png"
    img.write_bytes(b"\x89PNG")
    with pytest.raises(BackendResponseError) as mood_exc:
        await mood_ext.extract_mood([img], timeout_seconds=5.0)
    assert synth_key not in mood_exc.value.message
    assert "***REDACTED***" in mood_exc.value.message


async def test_google_genai_generate_music_uses_v1alpha_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestKey12345678901234567890")
    client_calls: list[dict[str, object]] = []

    class FakeModels:
        async def generate_content(self, **kwargs: object) -> object:
            _ = kwargs
            part = SimpleNamespace(inline_data=SimpleNamespace(data=b"ID3\x03\x00"))
            candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]))
            return SimpleNamespace(candidates=[candidate])

    def fake_client_cls(*, api_key: str, http_options: dict[str, str] | None = None) -> object:
        client_calls.append({"api_key": api_key, "http_options": http_options})
        return SimpleNamespace(aio=SimpleNamespace(models=FakeModels()))

    monkeypatch.setattr("google.genai.Client", fake_client_cls)
    backend = GoogleGenAILyriaBackend()
    raw = await backend.generate_music_bytes(
        model="lyria-3.5",
        prompt="ambient",
        audio_format="wav",
        duration_seconds=2.0,
        image_paths=[],
        timeout_seconds=5.0,
    )
    assert raw == b"ID3\x03\x00"
    assert client_calls == [
        {
            "api_key": "AIzaSyTestKey12345678901234567890",
            "http_options": {"api_version": "v1alpha"},
        }
    ]
