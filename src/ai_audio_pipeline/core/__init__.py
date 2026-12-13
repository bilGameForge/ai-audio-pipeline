"""Core pipeline orchestration and unified command dispatcher."""

from __future__ import annotations

from ai_audio_pipeline.core.dispatcher import COMMAND_REGISTRY, dispatch, dispatch_sync
from ai_audio_pipeline.core.pipeline import (
    STEM_LAYER_SPECS,
    PipelineContext,
    StemLayerSpec,
    crossfade_loop_cmd,
    default_context,
    export_stem_set,
    generate_music,
    stream_realtime_music,
    validate_music_routing,
    verify_stem_sync_cmd,
)

__all__ = [
    "COMMAND_REGISTRY",
    "STEM_LAYER_SPECS",
    "PipelineContext",
    "StemLayerSpec",
    "crossfade_loop_cmd",
    "default_context",
    "dispatch",
    "dispatch_sync",
    "export_stem_set",
    "generate_music",
    "stream_realtime_music",
    "validate_music_routing",
    "verify_stem_sync_cmd",
]
