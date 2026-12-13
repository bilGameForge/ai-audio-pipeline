"""Torture and fault-injection tests for atomic rollback and error contracts (TC-13)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_audio_pipeline import (
    AudioPlaybackUnavailableError,
    BackendResponseError,
    BackendTimeoutError,
    BackendUnavailableError,
    CrossfadeError,
    CrossfadeLoopRequest,
    ExportStemSetRequest,
    GenerateMusicRequest,
    PipelineContext,
    StemLayer,
    StemSyncError,
    StreamRealtimeRequest,
    dispatch,
)
from ai_audio_pipeline.audio_fx import SubprocessFFmpegRunner, crossfade_wav_loop
from ai_audio_pipeline.backends.base import FFmpegRunner
from ai_audio_pipeline.backends.fake import FakeLyriaBackend, FaultKind
from ai_audio_pipeline.backends.mood import FakeMoodExtractor
from ai_audio_pipeline.backends.playback import NullLiveAudioPlayer


def _make_ctx(
    *,
    faults: dict[int, FaultKind] | None = None,
    ffmpeg_runner: FFmpegRunner | None = None,
) -> PipelineContext:
    return PipelineContext(
        backend=FakeLyriaBackend(faults=faults),
        mood_extractor=FakeMoodExtractor(),
        live_player=NullLiveAudioPlayer(),
        ffmpeg_runner=ffmpeg_runner if ffmpeg_runner is not None else SubprocessFFmpegRunner(),
        timeout_seconds=10.0,
    )


def _assert_no_orphaned_files(project_root: Path, track_id: str) -> None:
    stems_dir = project_root / "assets/audio/stems" / track_id
    if stems_dir.exists():
        assert list(stems_dir.rglob("*.wav")) == []
        assert list(stems_dir.rglob("*.tmp*")) == []
        assert list(stems_dir.rglob(".tmp_*")) == []
    assert list(project_root.rglob("*.tmp*")) == []
    assert list(project_root.rglob(".tmp_*")) == []
    assert not (project_root / "default_bus_layout.tres").exists()
    assert not (project_root / "autoload/audio_manager.gd").exists()


async def test_tc13_pass2_timeout_leaves_zero_orphaned_files(tmp_path: Path) -> None:
    """Timeout on stem pass 2 raises BackendTimeoutError and leaves zero orphaned files."""
    ctx = _make_ctx(faults={1: BackendTimeoutError("timed out")})
    req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="fault_track",
        style_prompt="dark ambient",
        bpm=120,
        duration_seconds=2.0,
        wire_godot=True,
    )
    with pytest.raises(BackendTimeoutError, match="timed out"):
        await dispatch(req, ctx=ctx)

    _assert_no_orphaned_files(tmp_path, "fault_track")


async def test_tc13_pass3_connection_drop_leaves_zero_orphaned_files(tmp_path: Path) -> None:
    """Connection drop on stem pass 3 raises BackendUnavailableError and leaves zero files."""
    ctx = _make_ctx(faults={2: BackendUnavailableError("drop")})
    req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="fault_track",
        style_prompt="dark ambient",
        bpm=120,
        duration_seconds=2.0,
        wire_godot=True,
    )
    with pytest.raises(BackendUnavailableError, match="drop"):
        await dispatch(req, ctx=ctx)

    _assert_no_orphaned_files(tmp_path, "fault_track")


async def test_tc13_corrupt_pcm_and_wav_payload_raises_backend_response_error(
    tmp_path: Path,
) -> None:
    """Corrupt PCM/WAV payload raises BackendResponseError and leaves zero orphaned files."""
    realtime_ctx = _make_ctx(faults={0: "corrupt_wav"})
    stem_req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="fault_track",
        style_prompt="industrial",
        bpm=125,
        duration_seconds=2.0,
        wire_godot=True,
    )
    with pytest.raises(BackendResponseError):
        await dispatch(stem_req, ctx=realtime_ctx)
    _assert_no_orphaned_files(tmp_path, "fault_track")

    batch_ctx = _make_ctx(faults={0: "corrupt_wav"})
    music_req = GenerateMusicRequest(
        project_root=tmp_path,
        prompt="boss theme",
        name="corrupt_bgm",
        kind="bgm",
        model="lyria-3.5",
        audio_format="wav",
        duration_seconds=2.0,
    )
    with pytest.raises(BackendResponseError):
        await dispatch(music_req, ctx=batch_ctx)
    assert list(tmp_path.rglob("*.wav")) == []
    assert list(tmp_path.rglob(".tmp_*")) == []


async def test_tc13_frame_drift_without_normalization_rolls_back_and_preserves_existing(
    tmp_path: Path,
) -> None:
    """1-frame stem drift with normalize_frames=False raises StemSyncError and preserves prior."""
    faulty_ctx = _make_ctx(faults={1: "frame_drift"})
    fresh_req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="fault_track",
        style_prompt="tense synth",
        bpm=120,
        duration_seconds=2.0,
        normalize_frames=False,
        wire_godot=True,
    )
    with pytest.raises(StemSyncError):
        await dispatch(fresh_req, ctx=faulty_ctx)
    _assert_no_orphaned_files(tmp_path, "fault_track")

    clean_ctx = _make_ctx()
    seed_req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="fault_track",
        style_prompt="original valid score",
        bpm=120,
        duration_seconds=2.0,
        normalize_frames=True,
        wire_godot=True,
        overwrite=False,
    )
    seeded = await dispatch(seed_req, ctx=clean_ctx)
    original_bytes = {
        layer: res.output_path.read_bytes() for layer, res in seeded.stems.items()
    }

    overwrite_fault_req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="fault_track",
        style_prompt="drifted replacement",
        bpm=120,
        duration_seconds=2.0,
        normalize_frames=False,
        wire_godot=True,
        overwrite=True,
    )
    with pytest.raises(StemSyncError):
        await dispatch(overwrite_fault_req, ctx=_make_ctx(faults={1: "frame_drift"}))

    for layer, expected_data in original_bytes.items():
        assert seeded.stems[layer].output_path.read_bytes() == expected_data
    assert list(tmp_path.rglob(".tmp_*")) == []
    assert list(tmp_path.rglob("*.tmp*")) == []


async def test_tc13_ffmpeg_nonzero_exit_and_timeout_leave_zero_partial_outputs(
    tmp_path: Path,
) -> None:
    """Fake FFmpegRunner non-zero exit and timeout raise CrossfadeError with zero partials."""
    class _NonZeroRunner:
        def run(self, argv: list[str], timeout_seconds: float) -> tuple[int, str, str]:
            _ = (argv, timeout_seconds)
            return 2, "", "synthetic ffmpeg failure"

    class _TimeoutRunner:
        def run(self, argv: list[str], timeout_seconds: float) -> tuple[int, str, str]:
            _ = (argv, timeout_seconds)
            raise CrossfadeError("ffmpeg timed out")

    src_ctx = _make_ctx()
    src_res = await dispatch(
        GenerateMusicRequest(
            project_root=tmp_path,
            prompt="loop source",
            name="source_track",
            kind="bgm",
            model="lyria-3.5",
            audio_format="wav",
            duration_seconds=4.0,
            configure_godot_import=False,
        ),
        ctx=src_ctx,
    )

    out_nonzero = tmp_path / "assets/audio/music/out_nonzero.wav"
    with pytest.raises(CrossfadeError, match="synthetic ffmpeg failure"):
        await dispatch(
            CrossfadeLoopRequest(
                project_root=tmp_path,
                input_path=src_res.output_path,
                output_path=out_nonzero,
                crossfade_ms=250,
            ),
            ctx=_make_ctx(ffmpeg_runner=_NonZeroRunner()),
        )
    assert not out_nonzero.exists()

    out_timeout = tmp_path / "assets/audio/music/out_timeout.wav"
    with pytest.raises(CrossfadeError, match="timed out"):
        crossfade_wav_loop(
            src_res.output_path,
            out_timeout,
            250,
            runner=_TimeoutRunner(),
            timeout_seconds=1.0,
        )
    assert not out_timeout.exists()

    with pytest.raises(CrossfadeError, match="synthetic ffmpeg failure"):
        await dispatch(
            ExportStemSetRequest(
                project_root=tmp_path,
                track_id="xf_fault",
                style_prompt="synth",
                bpm=120,
                duration_seconds=2.0,
                crossfade_ms=100,
                wire_godot=True,
            ),
            ctx=_make_ctx(ffmpeg_runner=_NonZeroRunner()),
        )
    _assert_no_orphaned_files(tmp_path, "xf_fault")


async def test_tc13_play_live_with_null_player_raises_playback_unavailable(
    tmp_path: Path,
) -> None:
    """play_live=True with NullLiveAudioPlayer raises AudioPlaybackUnavailableError cleanly."""
    ctx = _make_ctx()

    with pytest.raises(AudioPlaybackUnavailableError):
        await dispatch(
            StreamRealtimeRequest(
                project_root=tmp_path,
                track_id="live_fault",
                layer=StemLayer.DRUMS,
                prompt="driving drums",
                bpm=120,
                duration_seconds=2.0,
                play_live=True,
            ),
            ctx=ctx,
        )
    _assert_no_orphaned_files(tmp_path, "live_fault")

    with pytest.raises(AudioPlaybackUnavailableError):
        await dispatch(
            ExportStemSetRequest(
                project_root=tmp_path,
                track_id="live_set_fault",
                style_prompt="driving synth",
                bpm=120,
                duration_seconds=2.0,
                play_live=True,
                wire_godot=True,
            ),
            ctx=ctx,
        )
    _assert_no_orphaned_files(tmp_path, "live_set_fault")
