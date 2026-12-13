"""Performance and memory budget tests for 3-stem 30s pipeline execution (TC-15)."""

from __future__ import annotations

import time
import tracemalloc
from pathlib import Path

from ai_audio_pipeline import (
    ExportStemSetRequest,
    PipelineContext,
    StemLayer,
    VerifyStemSyncRequest,
    WireGodotProjectRequest,
    dispatch,
)
from ai_audio_pipeline.audio_fx import SubprocessFFmpegRunner
from ai_audio_pipeline.backends.fake import FakeLyriaBackend
from ai_audio_pipeline.backends.mood import FakeMoodExtractor
from ai_audio_pipeline.backends.playback import NullLiveAudioPlayer

_MAX_WALL_SECONDS = 1.5
_MAX_PEAK_BYTES = 64 * 1024 * 1024  # 64 MiB


async def test_tc15_three_stem_30s_48khz_pipeline_within_time_and_memory_budgets(
    tmp_path: Path,
) -> None:
    """3-stem 30s @ 48kHz export + verify_stem_sync + wire_godot_project fits <1.5s & <64MiB."""
    ctx = PipelineContext(
        backend=FakeLyriaBackend(),
        mood_extractor=FakeMoodExtractor(),
        live_player=NullLiveAudioPlayer(),
        ffmpeg_runner=SubprocessFFmpegRunner(),
        timeout_seconds=60.0,
    )

    req = ExportStemSetRequest(
        project_root=tmp_path,
        track_id="perf_track",
        style_prompt="high energy cyberpunk synthwave",
        bpm=125,
        duration_seconds=30.0,
        layers=(StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY),
        crossfade_ms=0,
        normalize_frames=True,
        wire_godot=True,
    )

    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        start = time.perf_counter()

        export_res = await dispatch(req, ctx=ctx)
        sync_report = await dispatch(
            VerifyStemSyncRequest(
                project_root=tmp_path,
                track_id="perf_track",
                expected_duration_seconds=30.0,
            ),
            ctx=ctx,
        )
        wire_res = await dispatch(
            WireGodotProjectRequest(
                project_root=tmp_path,
                track_id="perf_track",
            ),
            ctx=ctx,
        )

        elapsed_seconds = time.perf_counter() - start
        _current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert export_res.sync_report.in_sync is True
    assert export_res.sync_report.expected_frame_count == 1_440_000
    assert sync_report.in_sync is True
    assert sync_report.expected_frame_count == 1_440_000
    assert wire_res.bus_result.bus_name == "Music"
    assert len(wire_res.import_results) == 3

    assert elapsed_seconds < _MAX_WALL_SECONDS, (
        f"3-stem 30s pipeline took {elapsed_seconds:.3f}s >= {_MAX_WALL_SECONDS}s"
    )
    assert peak_bytes < _MAX_PEAK_BYTES, (
        f"Peak traced allocation {peak_bytes} bytes >= {_MAX_PEAK_BYTES} bytes"
    )
