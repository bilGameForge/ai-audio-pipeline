# ai-audio-pipeline

Automated game audio generation, frame-locked stem export, FFmpeg loop crossfading, and Godot 4 integration powered by Google Lyria (`lyria-3.5`, `lyria-3-clip-preview`, and `models/lyria-realtime-exp`).

## Architecture & Layout

All capabilities live once in a single core dispatcher (`src/ai_audio_pipeline/core/dispatcher.py`) and are exposed uniformly across Python API, CLI (`ai-audio`), and the `google-lyria` MCP stdio server (`lyria-mcp` / `lyria_mcp.py`).

| Path | Purpose |
|---|---|
| `src/ai_audio_pipeline/core/` | Unified command dispatcher (`dispatch`, `dispatch_sync`) and pipeline orchestration |
| `src/ai_audio_pipeline/backends/` | `LyriaBackend`, `MoodExtractor`, `LiveAudioPlayer` protocols + Google GenAI & fake backends |
| `src/ai_audio_pipeline/godot/` | Non-destructive `.import`, `default_bus_layout.tres`, `autoload/audio_manager.gd`, `AGENTS.md` emitters |
| `src/ai_audio_pipeline/wav_utils.py` | WAV header inspection, frame normalization, and `verify_stem_sync` |
| `src/ai_audio_pipeline/audio_fx.py` | Subprocess FFmpeg equal-power loop-point crossfader (`shell=False`) |
| `src/ai_audio_pipeline/cli.py` | Thin CLI adapter (`ai-audio`) |
| `src/ai_audio_pipeline/mcp_server.py` | Thin `google-lyria` MCP stdio server (`lyria-mcp`) |
| `lyria_mcp.py` | Root MCP launcher shim |
| `scripts/verify.sh` | Composable 8-tier verification runner (`lint`, `smoke`, `unit`, `integration`, `system`, `perf`, `stress`, `torture`, `security`) |
| `docs/plans/01-ai-audio-pipeline-plan.md` | Contract-first architecture & pre-build test matrix |

## Quickstart

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# Deterministic offline dry run (fake Lyria backend)
.venv/bin/ai-audio --fake --json export-stems \
  --project-root /path/to/godot_project \
  --track-id cyber_chase \
  --style-prompt "125 BPM dark synthwave" \
  --bpm 125 \
  --duration-seconds 30

# Live Google GenAI mode (reads GEMINI_API_KEY / GOOGLE_API_KEY from env,
# or falls back to ~/.config/audio-build/credentials.toml / AI_AUDIO_CREDENTIALS_FILE)
.venv/bin/ai-audio generate-music \
  --project-root /path/to/godot_project \
  --prompt "melancholic orchestral piano boss theme" \
  --name boss_arena
```

### MCP Server (`google-lyria`)

```json
{
  "mcpServers": {
    "google-lyria": {
      "command": "/path/to/ai-audio-pipeline/.venv/bin/python",
      "args": ["/path/to/ai-audio-pipeline/lyria_mcp.py"]
    }
  }
}
```

## Verification Gates

```bash
scripts/verify.sh --quick
scripts/verify.sh
.venv/bin/pytest -q -rs --cov=ai_audio_pipeline --cov-branch --cov-fail-under=90 tests/
.venv/bin/ruff check .
.venv/bin/mypy src tests
```
