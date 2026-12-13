"""Unit tests for WAV inspection, PCM conversion, normalization, and stem sync."""

from __future__ import annotations

import io
import struct
import wave
from pathlib import Path

import pytest

from ai_audio_pipeline import wav_utils
from ai_audio_pipeline.errors import BackendResponseError, StemSyncError
from ai_audio_pipeline.wav_utils import (
    MAX_PCM_BYTES,
    inspect_wav,
    inspect_wav_bytes,
    normalize_wav_frames,
    pcm_to_wav_bytes,
    verify_stem_sync,
)


def _make_pcm(
    frames: int,
    channels: int = 2,
    sample_width: int = 2,
    fill_byte: int = 0x11,
) -> bytes:
    return bytes([fill_byte]) * (frames * channels * sample_width)


def _make_wav_raw(
    frames: int,
    sample_rate: int = 48000,
    channels: int = 2,
    sample_width: int = 2,
    pcm: bytes | None = None,
) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm if pcm is not None else _make_pcm(frames, channels, sample_width))
    return buf.getvalue()


def test_max_pcm_bytes_constant() -> None:
    assert MAX_PCM_BYTES == 200 * 1024 * 1024


def test_pcm_to_wav_bytes_valid_48khz_and_44100hz() -> None:
    pcm_48k = _make_pcm(frames=480, channels=2, sample_width=2)
    wav_48k = pcm_to_wav_bytes(pcm_48k, sample_rate=48000, channels=2, sample_width=2)
    meta_48k = inspect_wav_bytes(wav_48k, Path("test_48k.wav"))
    assert meta_48k.sample_rate == 48000
    assert meta_48k.channels == 2
    assert meta_48k.sample_width == 2
    assert meta_48k.frame_count == 480
    assert meta_48k.duration_seconds == pytest.approx(0.01)

    pcm_44k = _make_pcm(frames=441, channels=1, sample_width=2)
    wav_44k = pcm_to_wav_bytes(pcm_44k, sample_rate=44100, channels=1, sample_width=2)
    meta_44k = inspect_wav_bytes(wav_44k, Path("test_44k.wav"))
    assert meta_44k.sample_rate == 44100
    assert meta_44k.channels == 1
    assert meta_44k.sample_width == 2
    assert meta_44k.frame_count == 441
    assert meta_44k.duration_seconds == pytest.approx(0.01)


def test_pcm_to_wav_bytes_misaligned_raises() -> None:
    # 2 channels * 2 bytes = 4-byte frames; 5 bytes is misaligned
    with pytest.raises(BackendResponseError):
        pcm_to_wav_bytes(b"\x00" * 5, sample_rate=48000, channels=2, sample_width=2)


@pytest.mark.parametrize(
    ("sample_rate", "channels", "sample_width"),
    [
        (0, 2, 2),
        (-48000, 2, 2),
        (48000, 3, 2),
        (48000, 0, 2),
        (48000, 2, 1),
        (48000, 2, 3),
    ],
)
def test_pcm_to_wav_bytes_invalid_params_raises(
    sample_rate: int,
    channels: int,
    sample_width: int,
) -> None:
    with pytest.raises(BackendResponseError):
        pcm_to_wav_bytes(
            b"\x00" * 24,
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
        )


def test_pcm_to_wav_bytes_exceeds_max_pcm_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wav_utils, "MAX_PCM_BYTES", 16)
    # Exactly at boundary succeeds
    wav_ok = pcm_to_wav_bytes(b"\x00" * 16)
    assert inspect_wav_bytes(wav_ok, Path("ok.wav")).frame_count == 4

    # 1 frame over boundary fails
    with pytest.raises(BackendResponseError, match=r"MAX_PCM_BYTES|exceeds"):
        pcm_to_wav_bytes(b"\x00" * 20)


@pytest.mark.parametrize(
    "bad_bytes",
    [
        b"",
        b"NOTARIFF",
        b"RIFF\x24\x00\x00\x00WAVEfmt ",
        _make_wav_raw(frames=10)[:24],  # truncated header
        _make_wav_raw(frames=100)[:-8],  # truncated PCM payload
        _make_wav_raw(frames=0),  # zero frames
    ],
)
def test_inspect_wav_bytes_corrupt_or_empty_raises(bad_bytes: bytes) -> None:
    with pytest.raises(BackendResponseError):
        inspect_wav_bytes(bad_bytes, Path("bad.wav"))


@pytest.mark.parametrize(
    ("channels", "sample_width"),
    [
        (3, 2),
        (2, 1),
        (2, 3),
        (1, 4),
    ],
)
def test_inspect_wav_bytes_unsupported_format_raises(channels: int, sample_width: int) -> None:
    raw = _make_wav_raw(frames=10, channels=channels, sample_width=sample_width)
    with pytest.raises(BackendResponseError):
        inspect_wav_bytes(raw, Path("unsupported.wav"))


def test_inspect_wav_disk_and_missing(tmp_path: Path) -> None:
    wav_path = tmp_path / "stem.wav"
    wav_path.write_bytes(_make_wav_raw(frames=240, sample_rate=48000, channels=2, sample_width=2))

    meta = inspect_wav(wav_path)
    assert meta.path == wav_path
    assert meta.frame_count == 240
    assert meta.sample_rate == 48000

    with pytest.raises(BackendResponseError):
        inspect_wav(tmp_path / "missing.wav")


def test_normalize_wav_frames_trim_pad_and_exact() -> None:
    # Build deterministic ascending 16-bit samples so we can verify exact preservation
    pcm_samples = b"".join(struct.pack("<hh", i, -i) for i in range(1, 11))  # 10 stereo frames
    wav_10 = pcm_to_wav_bytes(pcm_samples, sample_rate=48000, channels=2, sample_width=2)

    # Trim 10 -> 6 frames
    trimmed = normalize_wav_frames(wav_10, target_frames=6)
    trimmed_meta = inspect_wav_bytes(trimmed, Path("trimmed.wav"))
    assert trimmed_meta.frame_count == 6
    with wave.open(io.BytesIO(trimmed), "rb") as wf:
        assert wf.readframes(6) == pcm_samples[: 6 * 4]

    # Pad 10 -> 14 frames
    padded = normalize_wav_frames(wav_10, target_frames=14)
    padded_meta = inspect_wav_bytes(padded, Path("padded.wav"))
    assert padded_meta.frame_count == 14
    with wave.open(io.BytesIO(padded), "rb") as wf:
        assert wf.readframes(14) == pcm_samples + (b"\x00" * (4 * 4))

    # Exact 10 -> 10 frames
    exact = normalize_wav_frames(wav_10, target_frames=10)
    assert inspect_wav_bytes(exact, Path("exact.wav")).frame_count == 10
    with wave.open(io.BytesIO(exact), "rb") as wf:
        assert wf.readframes(10) == pcm_samples


def test_normalize_wav_frames_header_mismatch_raises() -> None:
    wav_44k = _make_wav_raw(frames=100, sample_rate=44100, channels=2, sample_width=2)
    with pytest.raises(BackendResponseError):
        normalize_wav_frames(wav_44k, target_frames=100, expected_sample_rate=48000)

    wav_mono = _make_wav_raw(frames=100, sample_rate=48000, channels=1, sample_width=2)
    with pytest.raises(BackendResponseError):
        normalize_wav_frames(wav_mono, target_frames=100, expected_channels=2)


def test_verify_stem_sync_success(tmp_path: Path) -> None:
    frames = 48000
    stems = {
        "drums": tmp_path / "drums.wav",
        "bass": tmp_path / "bass.wav",
        "melody": tmp_path / "melody.wav",
    }
    for path in stems.values():
        path.write_bytes(
            _make_wav_raw(frames=frames, sample_rate=48000, channels=2, sample_width=2)
        )

    report = verify_stem_sync(stems, expected_sample_rate=48000, expected_duration_seconds=1.0)
    assert report.in_sync is True
    assert report.expected_sample_rate == 48000
    assert report.expected_frame_count == 48000
    assert report.mismatches == []
    assert set(report.stems.keys()) == {"drums", "bass", "melody"}


def test_verify_stem_sync_one_frame_drift_raises(tmp_path: Path) -> None:
    drums = tmp_path / "drums.wav"
    bass = tmp_path / "bass.wav"
    drums.write_bytes(_make_wav_raw(frames=4800, sample_rate=48000, channels=2))
    bass.write_bytes(_make_wav_raw(frames=4801, sample_rate=48000, channels=2))

    with pytest.raises(StemSyncError) as exc_info:
        verify_stem_sync({"drums": drums, "bass": bass}, expected_sample_rate=48000)

    assert "bass" in str(exc_info.value)


def test_verify_stem_sync_expected_duration_mismatch_raises(tmp_path: Path) -> None:
    drums = tmp_path / "drums.wav"
    bass = tmp_path / "bass.wav"
    drums.write_bytes(_make_wav_raw(frames=48000, sample_rate=48000, channels=2))
    bass.write_bytes(_make_wav_raw(frames=48000, sample_rate=48000, channels=2))

    with pytest.raises(StemSyncError):
        verify_stem_sync(
            {"drums": drums, "bass": bass},
            expected_sample_rate=48000,
            expected_duration_seconds=2.0,
        )


def test_verify_stem_sync_mono_and_sample_rate_and_no_raise_report(tmp_path: Path) -> None:
    drums = tmp_path / "drums.wav"
    bass = tmp_path / "bass.wav"
    drums.write_bytes(_make_wav_raw(frames=44100, sample_rate=44100, channels=1))
    bass.write_bytes(_make_wav_raw(frames=48000, sample_rate=48000, channels=2))

    report = verify_stem_sync(
        {"drums": drums, "bass": bass},
        expected_sample_rate=48000,
        expected_duration_seconds=1.0,
        raise_on_mismatch=False,
    )
    assert report.in_sync is False
    assert report.expected_sample_rate == 48000
    assert report.expected_frame_count == 48000
    assert len(report.mismatches) >= 3
    joined = "\n".join(report.mismatches)
    assert "drums" in joined
