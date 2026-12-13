"""Unified command registry and async/sync request dispatcher."""

from __future__ import annotations

import asyncio
from typing import overload

from pydantic import BaseModel

from ai_audio_pipeline.core.pipeline import (
    PipelineContext,
    crossfade_loop_cmd,
    default_context,
    export_stem_set,
    generate_music,
    stream_realtime_music,
    verify_stem_sync_cmd,
)
from ai_audio_pipeline.errors import ValidationError
from ai_audio_pipeline.godot import (
    configure_godot_import,
    ensure_music_bus,
    export_agent_rules,
    wire_godot_project,
)
from ai_audio_pipeline.models import (
    CommandName,
    CommandRequest,
    CommandResult,
    CrossfadeLoopRequest,
    CrossfadeLoopResult,
    EnsureMusicBusRequest,
    EnsureMusicBusResult,
    ExportAgentRulesRequest,
    ExportAgentRulesResult,
    ExportStemSetRequest,
    ExportStemSetResult,
    GenerateMusicRequest,
    GenerateMusicResult,
    GodotImportRequest,
    GodotImportResult,
    StemSyncReport,
    StreamRealtimeRequest,
    StreamRealtimeResult,
    VerifyStemSyncRequest,
    WireGodotProjectRequest,
    WireGodotProjectResult,
)

COMMAND_REGISTRY: dict[CommandName, type[BaseModel]] = {
    CommandName.GENERATE_MUSIC: GenerateMusicRequest,
    CommandName.STREAM_REALTIME_MUSIC: StreamRealtimeRequest,
    CommandName.EXPORT_STEM_SET: ExportStemSetRequest,
    CommandName.VERIFY_STEM_SYNC: VerifyStemSyncRequest,
    CommandName.CROSSFADE_LOOP: CrossfadeLoopRequest,
    CommandName.CONFIGURE_GODOT_IMPORT: GodotImportRequest,
    CommandName.ENSURE_MUSIC_BUS: EnsureMusicBusRequest,
    CommandName.WIRE_GODOT_PROJECT: WireGodotProjectRequest,
    CommandName.EXPORT_AGENT_RULES: ExportAgentRulesRequest,
}


@overload
async def dispatch(
    request: GenerateMusicRequest, ctx: PipelineContext | None = None
) -> GenerateMusicResult: ...


@overload
async def dispatch(
    request: StreamRealtimeRequest, ctx: PipelineContext | None = None
) -> StreamRealtimeResult: ...


@overload
async def dispatch(
    request: ExportStemSetRequest, ctx: PipelineContext | None = None
) -> ExportStemSetResult: ...


@overload
async def dispatch(
    request: VerifyStemSyncRequest, ctx: PipelineContext | None = None
) -> StemSyncReport: ...


@overload
async def dispatch(
    request: CrossfadeLoopRequest, ctx: PipelineContext | None = None
) -> CrossfadeLoopResult: ...


@overload
async def dispatch(
    request: GodotImportRequest, ctx: PipelineContext | None = None
) -> GodotImportResult: ...


@overload
async def dispatch(
    request: EnsureMusicBusRequest, ctx: PipelineContext | None = None
) -> EnsureMusicBusResult: ...


@overload
async def dispatch(
    request: WireGodotProjectRequest, ctx: PipelineContext | None = None
) -> WireGodotProjectResult: ...


@overload
async def dispatch(
    request: ExportAgentRulesRequest, ctx: PipelineContext | None = None
) -> ExportAgentRulesResult: ...


@overload
async def dispatch(
    request: CommandRequest, ctx: PipelineContext | None = None
) -> CommandResult: ...


async def dispatch(request: CommandRequest, ctx: PipelineContext | None = None) -> CommandResult:
    """Route a typed CommandRequest to its corresponding pipeline or Godot handler."""
    active_ctx = ctx if ctx is not None else default_context()

    if isinstance(request, GenerateMusicRequest):
        return await generate_music(request, active_ctx)
    if isinstance(request, StreamRealtimeRequest):
        return await stream_realtime_music(request, active_ctx)
    if isinstance(request, ExportStemSetRequest):
        return await export_stem_set(request, active_ctx)
    if isinstance(request, VerifyStemSyncRequest):
        return verify_stem_sync_cmd(request)
    if isinstance(request, CrossfadeLoopRequest):
        return crossfade_loop_cmd(request, active_ctx)
    if isinstance(request, GodotImportRequest):
        return configure_godot_import(request)
    if isinstance(request, EnsureMusicBusRequest):
        return ensure_music_bus(request)
    if isinstance(request, WireGodotProjectRequest):
        return wire_godot_project(request)
    if isinstance(request, ExportAgentRulesRequest):
        return export_agent_rules(request)

    raise ValidationError(  # pragma: no cover
        f"Unsupported request type: {type(request).__name__}",
        field="request",
    )


@overload
def dispatch_sync(
    request: GenerateMusicRequest, ctx: PipelineContext | None = None
) -> GenerateMusicResult: ...


@overload
def dispatch_sync(
    request: StreamRealtimeRequest, ctx: PipelineContext | None = None
) -> StreamRealtimeResult: ...


@overload
def dispatch_sync(
    request: ExportStemSetRequest, ctx: PipelineContext | None = None
) -> ExportStemSetResult: ...


@overload
def dispatch_sync(
    request: VerifyStemSyncRequest, ctx: PipelineContext | None = None
) -> StemSyncReport: ...


@overload
def dispatch_sync(
    request: CrossfadeLoopRequest, ctx: PipelineContext | None = None
) -> CrossfadeLoopResult: ...


@overload
def dispatch_sync(
    request: GodotImportRequest, ctx: PipelineContext | None = None
) -> GodotImportResult: ...


@overload
def dispatch_sync(
    request: EnsureMusicBusRequest, ctx: PipelineContext | None = None
) -> EnsureMusicBusResult: ...


@overload
def dispatch_sync(
    request: WireGodotProjectRequest, ctx: PipelineContext | None = None
) -> WireGodotProjectResult: ...


@overload
def dispatch_sync(
    request: ExportAgentRulesRequest, ctx: PipelineContext | None = None
) -> ExportAgentRulesResult: ...


@overload
def dispatch_sync(
    request: CommandRequest, ctx: PipelineContext | None = None
) -> CommandResult: ...


def dispatch_sync(request: CommandRequest, ctx: PipelineContext | None = None) -> CommandResult:
    """Synchronously execute dispatch() outside a running asyncio event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(dispatch(request, ctx=ctx))
    raise RuntimeError(
        "dispatch_sync() cannot be called inside a running asyncio event loop; "
        "use `await dispatch(...)` instead."
    )
