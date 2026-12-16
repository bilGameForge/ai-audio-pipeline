---
status: COMPLETE — live-test fixes committed (44c7a51); lyria-realtime-exp confirmed retired on 2026-12-15
next: Decide whether to adapt export-stems / stream-realtime for lyria-realtime-exp retirement
depends: []
---

# Checkpoint — ai-audio-pipeline Status

**Timestamp:** 2026-12-15T23:31:00-05:00  
**Branch / HEAD:** `main` @ `44c7a51` (plus this checkpoint commit; no background processes)  
**Plan:** [`docs/plans/01-ai-audio-pipeline-plan.md`](plans/01-ai-audio-pipeline-plan.md)  
**Source Spec:** [`spec/01-build-spec.md`](../spec/01-build-spec.md)

## Status
All 7 tasks (Waves 0–4) are implemented, verified green across all 8 offline test tiers (`118 passed`, `93.09%` coverage), and **live-verified end-to-end** against Google GenAI (`lyria-3.5`, `lyria-3-clip-preview`, `models/lyria-realtime-exp`) and the registered `google-lyria` MCP server.

## User Request & Decisions
- Resumed after billing restoration (`"billing is now restored. run 1 and 2 and 3"`): ran live `generate-music`, `stream-realtime`/`export-stems`, and verified `google-lyria` MCP tools in a fresh Antigravity session.
- Committed live-verified fixes (`v1alpha` routing, FFmpeg MP3->WAV decoding, regression tests, checkpoint) to `main` (`44c7a51`).
- Confirmed live `models/lyria-realtime-exp` shutdown on `2026-12-15` and removed temporary scratch outputs.

## Implemented Artifacts
- **Packaging & Gates:** `pyproject.toml`, `.gitignore`, `README.md`, `scripts/verify.sh`, `.venv` (Python 3.13.7 via `uv`, `mcp==2.3.0`, `google-genai==3.9.0`, `pydantic==2.14.4`).
- **Contracts & Trust Boundaries:** `src/ai_audio_pipeline/{__init__,errors,models,paths}.py`.
- **Audio & FFmpeg:** `src/ai_audio_pipeline/wav_utils.py`, `src/ai_audio_pipeline/audio_fx.py`.
- **Backends:** `src/ai_audio_pipeline/backends/{__init__,base,fake,google_genai,mood,playback}.py`.
- **Core Dispatcher & Pipeline:** `src/ai_audio_pipeline/core/{__init__,pipeline,dispatcher}.py`.
- **Godot 4 Integration:** `src/ai_audio_pipeline/godot/{__init__,importer,bus_layout,templates,wiring}.py`.
- **Surfaces:** `src/ai_audio_pipeline/cli.py` (`ai-audio`), `src/ai_audio_pipeline/mcp_server.py` (`lyria-mcp` using `mcp 2.3.0` `MCPServer`), `lyria_mcp.py`.

## Verified Gate Outputs
- `scripts/verify.sh` → `PASS 15/15 17s` across `lint`, `smoke`, `unit`, `integration`, `system`, `perf`, `stress`, `torture`, `security` (0 failures, 0 skips)
- `.venv/bin/pytest -q -rs --cov=ai_audio_pipeline --cov-branch --cov-report=term-missing --cov-fail-under=90 tests/` → `118 passed in 11.17s` (`93.09%` total)
- `.venv/bin/ruff check .` → `All checks passed!`
- `.venv/bin/mypy src tests` → `Success: no issues found in 36 source files`
- `google-lyria` MCP server (`verify_stem_sync`, `export_agent_rules`) → live MCP tool calls succeeded in Antigravity session

## Live Smoke Test & Bug Fixes
- **Fixes from live API testing (committed in `44c7a51`):**
  1. `GoogleGenAILyriaBackend.generate_music_bytes` (`src/ai_audio_pipeline/backends/google_genai.py`): switched `self._build_client(api_key, api_version="v1alpha")` because `models/lyria-3.5` and `models/lyria-3-clip-preview` are only exposed on `v1alpha` (default `v1` returned `404 NOT_FOUND`).
  2. `decode_mp3_to_wav_bytes` / `is_mp3_bytes` (`src/ai_audio_pipeline/audio_fx.py`, `src/ai_audio_pipeline/core/pipeline.py`): `lyria-3.5` returns `audio/mpeg` (`ID3...`), so `generate_music` now decodes MP3 responses via FFmpeg into uncompressed 44.1 kHz 16-bit stereo PCM WAV when `audio_format="wav"`.
  3. Added regression unit tests in `tests/unit/test_backends.py` and `tests/unit/test_pipeline.py`.
- **Live results (2026-12-14, scratch Godot project):**
  1. `ai-audio --json generate-music` (`lyria-3.5`, `wav`) → `bgm_smoke_test_full.wav` (44.1 kHz, 7,708,032 frames, ~174.79s) + `.import`.
  2. `ai-audio --json generate-music` (`lyria-3-clip-preview`, `mp3`, `loop`) → `loop_smoke_loop.mp3` + `.import`.
  3. `ai-audio --json stream-realtime` & `export-stems` (`models/lyria-realtime-exp`, 125 BPM, 3s) → aligned 48 kHz 144,000-frame `drums`/`bass`/`melody` WAVs (`in_sync: true`), `.import` files, `default_bus_layout.tres`, and `autoload/audio_manager.gd`.
  4. `google-lyria` MCP tools (`verify_stem_sync`, `export_agent_rules`) → verified live in session.

## Dead Ends & Gotchas
- **Default API version `v1`/`v1beta` returns `404 NOT_FOUND` for `models/lyria-3.5` and `models/lyria-3-clip-preview`:** both require `http_options={"api_version": "v1alpha"}`.
- **`lyria-3.5` returns `audio/mpeg` (`ID3...`) even for `wav` output requests:** must decode MP3 to 44.1 kHz 16-bit stereo PCM WAV via `ffmpeg` (`decode_mp3_to_wav_bytes`), rather than passing raw bytes straight to `inspect_wav_bytes`.
- **Transient empty audio response on `lyria-3.5`:** one concurrent `generate-music` call returned `"Lyria backend returned no audio bytes"` (`29s`), while a subsequent retry succeeded (`27s`).
- **`models/lyria-realtime-exp` retired on 2026-12-15:** Live calls succeeded on 2026-12-14, but live `.venv/bin/ai-audio --json stream-realtime` on 2026-12-15 failed with `BACKEND_RESPONSE_ERROR`: `received 1008 (policy violation) This model models/lyria-realtime-exp is no longer available`. Google's Live Music (`BidiGenerateMusic` / `live.music.connect`) API currently has no drop-in real-time replacement; `lyria-3.5` and `lyria-3-clip-preview` (`generate-music`) remain active for non-real-time generation.

## Working Tree & Scratch Artifacts
- **Clean working tree** on `main` (no `git remote` configured).
- **Scratch Godot smoke output:** removed.

## Next Steps
1. Decide whether to gate/deprecate live `stream-realtime` & `export-stems` calls (preserving `--fake` offline workflows) or adapt multi-stem generation to `lyria-3.5` / `lyria-3-clip-preview` if non-realtime stems are desired.
2. Add a `git remote` and push when ready.
