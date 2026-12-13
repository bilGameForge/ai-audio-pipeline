"""Stress and concurrency tests for parallel stem export and Godot wiring (TC-12)."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from ai_audio_pipeline import (
    EnsureMusicBusRequest,
    ExportStemSetRequest,
    ExportStemSetResult,
    PipelineContext,
    StemLayer,
    ValidationError,
    VerifyStemSyncRequest,
    dispatch,
)
from ai_audio_pipeline.audio_fx import SubprocessFFmpegRunner
from ai_audio_pipeline.backends.fake import FakeLyriaBackend
from ai_audio_pipeline.backends.mood import FakeMoodExtractor
from ai_audio_pipeline.backends.playback import NullLiveAudioPlayer

_MUSIC_BUS_NAME_RE = re.compile(r'^bus/\d+/name\s*=\s*&?"Music"\s*$', re.MULTILINE)


def _make_ctx() -> PipelineContext:
    return PipelineContext(
        backend=FakeLyriaBackend(),
        mood_extractor=FakeMoodExtractor(),
        live_player=NullLiveAudioPlayer(),
        ffmpeg_runner=SubprocessFFmpegRunner(),
        timeout_seconds=60.0,
    )


async def test_tc12_eight_parallel_distinct_tracks_shared_godot_root(tmp_path: Path) -> None:
    """8 parallel export_stem_set workers on one Godot root produce synced stems and 1 Music bus."""
    ctx = _make_ctx()
    track_ids = [f"track_{idx}" for idx in range(8)]

    requests = [
        ExportStemSetRequest(
            project_root=tmp_path,
            track_id=track_id,
            style_prompt=f"parallel synth groove {idx}",
            bpm=120 + idx,
            duration_seconds=1.0,
            layers=(StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY),
            wire_godot=True,
            overwrite=False,
        )
        for idx, track_id in enumerate(track_ids)
    ]

    results = await asyncio.gather(*(dispatch(req, ctx=ctx) for req in requests))
    assert len(results) == 8

    for track_id, res in zip(track_ids, results, strict=True):
        assert res.track_id == track_id
        assert res.sync_report.in_sync is True
        assert res.sync_report.expected_sample_rate == 48000
        assert res.sync_report.expected_frame_count == 48000
        assert res.godot_wiring is not None

        for layer in (StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY):
            stem_res = res.stems[layer]
            assert stem_res.output_path.is_file()
            assert stem_res.import_file is not None
            assert stem_res.import_file.is_file()

        verified = await dispatch(
            VerifyStemSyncRequest(
                project_root=tmp_path,
                track_id=track_id,
                expected_duration_seconds=1.0,
            ),
            ctx=ctx,
        )
        assert verified.in_sync is True
        assert verified.expected_frame_count == 48000

    bus_layout_path = tmp_path / "default_bus_layout.tres"
    assert bus_layout_path.is_file()
    bus_text = bus_layout_path.read_text(encoding="utf-8")
    assert len(_MUSIC_BUS_NAME_RE.findall(bus_text)) == 1
    bus_check = await dispatch(EnsureMusicBusRequest(project_root=tmp_path), ctx=ctx)
    assert bus_check.added_bus is False

    assert (tmp_path / "autoload/audio_manager.gd").is_file()
    assert list(tmp_path.rglob(".tmp_*")) == []


async def test_tc12_eight_parallel_distinct_roots(tmp_path: Path) -> None:
    """8 parallel export_stem_set workers on isolated project roots complete without cross-talk."""
    ctx = _make_ctx()
    track_ids = [f"track_{idx}" for idx in range(8)]
    roots = [tmp_path / f"project_{idx}" for idx in range(8)]

    requests = [
        ExportStemSetRequest(
            project_root=root,
            track_id=track_id,
            style_prompt=f"isolated theme {idx}",
            bpm=110 + idx,
            duration_seconds=1.0,
            layers=(StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY),
            wire_godot=True,
            overwrite=False,
        )
        for idx, (root, track_id) in enumerate(zip(roots, track_ids, strict=True))
    ]

    results = await asyncio.gather(*(dispatch(req, ctx=ctx) for req in requests))
    assert len(results) == 8

    for root, track_id, res in zip(roots, track_ids, results, strict=True):
        assert res.sync_report.in_sync is True
        verified = await dispatch(
            VerifyStemSyncRequest(
                project_root=root,
                track_id=track_id,
                expected_duration_seconds=1.0,
            ),
            ctx=ctx,
        )
        assert verified.in_sync is True
        bus_text = (root / "default_bus_layout.tres").read_text(encoding="utf-8")
        assert len(_MUSIC_BUS_NAME_RE.findall(bus_text)) == 1
        assert list(root.rglob(".tmp_*")) == []


async def test_tc12_colliding_same_track_id_overwrite_false_is_safe(tmp_path: Path) -> None:
    """Colliding parallel export_stem_set calls on the same track_id never corrupt WAV or TRES."""
    ctx = _make_ctx()
    requests = [
        ExportStemSetRequest(
            project_root=tmp_path,
            track_id="shared_track",
            style_prompt=f"collision test {idx}",
            bpm=128,
            duration_seconds=1.0,
            layers=(StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY),
            wire_godot=True,
            overwrite=False,
        )
        for idx in range(8)
    ]

    outcomes = await asyncio.gather(
        *(dispatch(req, ctx=ctx) for req in requests),
        return_exceptions=True,
    )

    successes = [item for item in outcomes if isinstance(item, ExportStemSetResult)]
    failures = [item for item in outcomes if isinstance(item, BaseException)]

    assert len(successes) >= 1
    assert len(successes) + len(failures) == 8
    for err in failures:
        assert isinstance(err, ValidationError)
        assert err.field == "overwrite"

    verified = await dispatch(
        VerifyStemSyncRequest(
            project_root=tmp_path,
            track_id="shared_track",
            expected_duration_seconds=1.0,
        ),
        ctx=ctx,
    )
    assert verified.in_sync is True
    assert verified.expected_frame_count == 48000

    bus_layout_path = tmp_path / "default_bus_layout.tres"
    assert bus_layout_path.is_file()
    bus_text = bus_layout_path.read_text(encoding="utf-8")
    assert len(_MUSIC_BUS_NAME_RE.findall(bus_text)) == 1
    bus_check = await dispatch(EnsureMusicBusRequest(project_root=tmp_path), ctx=ctx)
    assert bus_check.added_bus is False

    assert list(tmp_path.rglob(".tmp_*")) == []
