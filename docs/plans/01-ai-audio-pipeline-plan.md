# Implementation Plan: AI Game Audio Automation Pipeline (Godot 4 + Google Lyria)

**Source spec:** [`spec/01-build-spec.md`](../../spec/01-build-spec.md)  
**Skills applied:** `planning-with-contracts`, `designing-uniform-surfaces`, `designing-exhaustive-test-cases`, `layered-verification-gates`

---

## 1. Goal

Build `ai-audio-pipeline`, a Python 3.11+ package exposing a unified core command dispatcher, CLI (`ai-audio`), and `google-lyria` MCP server (`lyria-mcp` / `lyria_mcp.py`) that generates master WAV tracks (`lyria-3.5` with optional concept-art image conditioning), 30s MP3 placeholder loops (`lyria-3-clip-preview`), and frame-aligned 48 kHz interactive stem sets (`models/lyria-realtime-exp`, single-pass and 3-pass batch export with optional FFmpeg seamless loop crossfading), and wires them non-destructively into Godot 4.3+ projects (`.import`, `default_bus_layout.tres`, `autoload/audio_manager.gd`, and drop-in `AGENTS.md`).

---

## 2. Motivation (Measured)

- **Observed:** No baseline measurements yet (greenfield repository containing only `spec/01-build-spec.md` and empty `src/`, `tests/`, `docs/` directories).
- **Spec-driven failure modes this plan prevents upfront:**
  1. Double-encoding artifacts from feeding lossy audio into Godot's importer (enforced via `lyria-3.5` -> uncompressed 44.1 kHz 16-bit stereo PCM WAV).
  2. Stem desynchronization inside Godot's `AudioStreamSynchronized` when multi-pass stems drift in sample rate or frame count (enforced via `verify_stem_sync` with 0-frame drift tolerance and exact target frame sizing).
  3. Audible loop clicks on exported WAV loops (mitigated via optional FFmpeg equal-power loop-point crossfade preserving exact target duration).
  4. Manual multi-pass orchestration drift and partial-file corruption when an agent exports drums/bass/melody separately (mitigated via atomic 3-pass `export_stem_set` with rollback on mid-batch failure).
  5. Destructive overwrites of existing Godot `.import` UIDs, custom audio buses, or overlapping `AudioManager.gd` crossfade tweens.

---

## 3. Current -> Proposed Architecture

```text
Current:
  spec/01-build-spec.md (specification only; empty src/, tests/, docs/)

Proposed:
  Surfaces (thin adapters, zero business logic):
    ├── CLI (`ai-audio` -> src/ai_audio_pipeline/cli.py)
    ├── MCP Server (`google-lyria` -> src/ai_audio_pipeline/mcp_server.py + lyria_mcp.py shim)
    └── Python API (`ai_audio_pipeline.dispatch(...)`)
              │
              ▼
  Single Core Dispatcher (`src/ai_audio_pipeline/core/dispatcher.py`)
    ├── Trust Boundary & Path Validator (`paths.py`: snake_case, root containment, caps)
    ├── Audio Generation & Batch Stem Pipeline (`core/pipeline.py`)
    │     ├── LyriaBackend Protocol (`backends/base.py`)
    │     │     ├── GoogleGenAILyriaBackend (`backends/google_genai.py`)
    │     │     └── FakeLyriaBackend (`backends/fake.py`, deterministic PCM/MP3 + fault injection)
    │     ├── MoodExtractor Protocol (`backends/mood.py`, optional image->mood for realtime stems)
    │     ├── LiveAudioPlayer Protocol (`backends/playback.py`, opt-in when play_live=True)
    │     ├── FFmpegLoopCrossfader (`audio_fx.py`, subprocess argv, no shell)
    │     └── WAV Inspector & Stem Sync Verifier (`wav_utils.py`, stdlib wave)
    └── Godot 4 Integrator (`godot/`)
          ├── ImportConfigPatcher (`godot/importer.py`: non-destructive .import writer)
          ├── BusLayoutPatcher (`godot/bus_layout.py`: ensures "Music" bus in default_bus_layout.tres)
          ├── AudioManagerEmitter (`godot/templates.py`: autoload/audio_manager.gd + AGENTS.md)
          └── ProjectWirer (`godot/wiring.py`: idempotent composition + optional project.godot autoload)
```

---

## 4. Contracts & Schemas

### 4.1 Uniform Surface Matrix (`designing-uniform-surfaces`)

Every capability is defined once in `core/dispatcher.py` and exposed identically across all product surfaces:

| Capability | Core Command (`CommandName`) | CLI Subcommand (`ai-audio ...`) | MCP Tool (`google-lyria`) | Python API |
|---|---|---|---|---|
| Generate master track or 30s loop | `generate_music` | `ai-audio generate-music` | `generate_music` | `dispatch(GenerateMusicRequest)` |
| Stream/export single realtime stem | `stream_realtime_music` | `ai-audio stream-realtime` | `stream_realtime_music` | `dispatch(StreamRealtimeRequest)` |
| Batch 3-pass (or N-layer) stem export + sync | `export_stem_set` | `ai-audio export-stems` | `export_stem_set` | `dispatch(ExportStemSetRequest)` |
| Verify stem WAV format & frame alignment | `verify_stem_sync` | `ai-audio verify-sync` | `verify_stem_sync` | `dispatch(VerifyStemSyncRequest)` |
| Seamless loop-point crossfade (FFmpeg) | `crossfade_loop` | `ai-audio crossfade-loop` | `crossfade_loop` | `dispatch(CrossfadeLoopRequest)` |
| Configure Godot `.import` loop metadata | `configure_godot_import` | `ai-audio godot import-config` | `configure_godot_import` | `dispatch(GodotImportRequest)` |
| Ensure `"Music"` bus in `default_bus_layout.tres` | `ensure_music_bus` | `ai-audio godot ensure-bus` | `ensure_music_bus` | `dispatch(EnsureMusicBusRequest)` |
| Emit `AudioManager.gd` & wire Godot project | `wire_godot_project` | `ai-audio godot wire` | `wire_godot_project` | `dispatch(WireGodotProjectRequest)` |
| Emit drop-in Godot agent rules (`AGENTS.md`) | `export_agent_rules` | `ai-audio godot export-rules` | `export_agent_rules` | `dispatch(ExportAgentRulesRequest)` |

**Explicit Surface Exclusion Table:**
| Excluded Surface | Reason |
|---|---|
| GUI / Keyboard / Pointer | Headless CLI + MCP + Python SDK toolchain; no graphical desktop/TUI client exists in scope. |
| HTTP/REST daemon | Agent integration uses MCP stdio/SDK transport and CLI subprocess; no network listener required (reduces attack surface). |

### 4.2 Typed Error Hierarchy (`src/ai_audio_pipeline/errors.py`)

```python
class AudioPipelineError(Exception):
    code: str
    details: dict[str, object]

class ValidationError(AudioPipelineError):        # code = "VALIDATION_ERROR" (exit 2)
    field: str

class PathBoundaryError(AudioPipelineError):      # code = "PATH_BOUNDARY_ERROR" (exit 3)
    path: str

class BackendUnavailableError(AudioPipelineError): # code = "BACKEND_UNAVAILABLE" (exit 4)
class BackendTimeoutError(AudioPipelineError):     # code = "BACKEND_TIMEOUT" (exit 5)
class BackendResponseError(AudioPipelineError):    # code = "BACKEND_RESPONSE_ERROR" (exit 6)
class StemSyncError(AudioPipelineError):           # code = "STEM_SYNC_ERROR" (exit 7)
class CrossfadeError(AudioPipelineError):          # code = "CROSSFADE_ERROR" (exit 8)
class GodotIntegrationError(AudioPipelineError):   # code = "GODOT_INTEGRATION_ERROR" (exit 9)
class AudioPlaybackUnavailableError(AudioPipelineError): # code = "PLAYBACK_UNAVAILABLE" (exit 10)
```

### 4.3 Domain & Request/Response Contracts (`src/ai_audio_pipeline/models.py`)

```python
from enum import StrEnum
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class MusicModel(StrEnum):
    LYRIA_3_5 = "lyria-3.5"
    LYRIA_3_CLIP = "lyria-3-clip-preview"
    LYRIA_REALTIME = "models/lyria-realtime-exp"

class AudioFormat(StrEnum):
    WAV = "wav"
    MP3 = "mp3"

class StemLayer(StrEnum):
    DRUMS = "drums"
    BASS = "bass"
    MELODY = "melody"
    AMBIENT = "ambient"

class LoopKind(StrEnum):
    BGM = "bgm"           # res://assets/audio/music/bgm_<name>_full.wav (loop_mode=1)
    LOOP = "loop"         # res://assets/audio/music/loop_<name>.mp3 (loop=true)
    STEM = "stem"         # res://assets/audio/stems/<track_id>/<track_id>_<layer>.wav (loop_mode=1)
    STINGER = "stinger"   # res://assets/audio/sfx/stinger_<name>.wav (loop_mode=0)

class WavMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)
    path: Path
    sample_rate: int          # 44100 (lyria-3.5) or 48000 (lyria-realtime-exp)
    channels: int             # 2 (stereo)
    sample_width: int         # 2 (16-bit PCM)
    frame_count: int
    duration_seconds: float

class GenerateMusicRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    prompt: str = Field(min_length=1, max_length=4000)
    name: str                         # strict snake_case: ^[a-z][a-z0-9_]{0,63}$
    kind: Literal["bgm", "loop", "stinger"] = "bgm"
    model: Literal["lyria-3.5", "lyria-3-clip-preview"] = "lyria-3.5"
    audio_format: Literal["wav", "mp3"] = "wav"
    duration_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    image_paths: list[Path] = Field(default_factory=list, max_length=10)
    crossfade_ms: int = Field(default=0, ge=0, le=5000)
    configure_godot_import: bool = True
    overwrite: bool = False

class GenerateMusicResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    output_path: Path
    res_path: str
    model: str
    audio_format: str
    sample_rate: int | None
    frame_count: int | None
    duration_seconds: float
    crossfade_ms: int
    import_file: Path | None
    image_count: int

class StreamRealtimeRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    track_id: str                     # strict snake_case
    layer: StemLayer
    prompt: str = Field(min_length=1, max_length=4000)
    bpm: int = Field(ge=40, le=240)
    duration_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    mute_drums: bool = False
    mute_bass: bool = False
    play_live: bool = False
    crossfade_ms: int = Field(default=0, ge=0, le=5000)
    configure_godot_import: bool = True
    overwrite: bool = False

class StreamRealtimeResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    output_path: Path
    res_path: str
    track_id: str
    layer: StemLayer
    bpm: int
    wav: WavMetadata
    crossfade_ms: int
    import_file: Path | None

class ExportStemSetRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    track_id: str                     # strict snake_case
    style_prompt: str = Field(min_length=1, max_length=3500)
    bpm: int = Field(ge=40, le=240)
    duration_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    layers: tuple[StemLayer, ...] = (StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY)
    image_paths: list[Path] = Field(default_factory=list, max_length=10)
    play_live: bool = False
    crossfade_ms: int = Field(default=0, ge=0, le=5000)
    normalize_frames: bool = True
    wire_godot: bool = True
    overwrite: bool = False

class StemSyncReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    in_sync: bool
    expected_sample_rate: int
    expected_frame_count: int
    stems: dict[str, WavMetadata]
    mismatches: list[str]

class ExportStemSetResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    track_id: str
    bpm: int
    duration_seconds: float
    stems: dict[StemLayer, StreamRealtimeResult]
    sync_report: StemSyncReport
    mood_descriptor: str | None
    godot_wiring: "WireGodotProjectResult | None"

class VerifyStemSyncRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    track_id: str
    expected_duration_seconds: float | None = Field(default=None, ge=1.0, le=300.0)
    expected_sample_rate: int = 48000
    layers: tuple[StemLayer, ...] = (StemLayer.DRUMS, StemLayer.BASS, StemLayer.MELODY)

class CrossfadeLoopRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    input_path: Path
    output_path: Path
    crossfade_ms: int = Field(ge=10, le=5000)
    target_duration_seconds: float | None = Field(default=None, ge=0.5, le=300.0)
    overwrite: bool = False

class CrossfadeLoopResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    output_path: Path
    wav: WavMetadata
    crossfade_ms: int

class GodotImportRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    audio_path: Path
    loop_enabled: bool

class GodotImportResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    import_path: Path
    loop_enabled: bool
    created: bool
    preserved_uid: str | None

class EnsureMusicBusRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    bus_name: str = "Music"

class EnsureMusicBusResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    bus_layout_path: Path
    bus_name: str
    bus_index: int
    created_file: bool
    added_bus: bool

class WireGodotProjectRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    track_id: str | None = None
    audio_paths: list[Path] = Field(default_factory=list)
    register_autoload: bool = False
    overwrite_manager: bool = False

class WireGodotProjectResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    bus_result: EnsureMusicBusResult
    audio_manager_path: Path
    audio_manager_written: bool
    import_results: list[GodotImportResult]
    autoload_registered: bool

class ExportAgentRulesRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    project_root: Path
    filename: Literal["AGENTS.md", "CLAUDE.md", ".cursorrules"] = "AGENTS.md"
    overwrite: bool = False

class ExportAgentRulesResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    output_path: Path
    written: bool
```

### 4.4 Backend & Driver Protocols (`src/ai_audio_pipeline/backends/base.py`)

```python
from typing import Protocol

class LyriaBackend(Protocol):
    async def generate_music_bytes(
        self,
        *,
        model: str,
        prompt: str,
        audio_format: str,
        duration_seconds: float,
        image_paths: list[Path],
        timeout_seconds: float,
    ) -> bytes: ...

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
        """Returns raw 48 kHz, 16-bit signed LE, stereo PCM bytes."""

class MoodExtractor(Protocol):
    async def extract_mood(self, image_paths: list[Path], timeout_seconds: float) -> str: ...

class LiveAudioPlayer(Protocol):
    def play_pcm(self, pcm_bytes: bytes, sample_rate: int, channels: int, sample_width: int) -> None: ...

class FFmpegRunner(Protocol):
    def run(self, argv: list[str], timeout_seconds: float) -> tuple[int, str, str]: ...
```

### 4.5 Model/Format Routing Rules (Enforced in Core)

1. `model="lyria-3.5"` requires `audio_format="wav"` (44,100 Hz, 16-bit stereo PCM) and `kind in {"bgm", "stinger"}`.
2. `model="lyria-3-clip-preview"` requires `audio_format="mp3"`, `kind="loop"`, and `duration_seconds <= 30.0`.
3. `stream_realtime_music` always uses `models/lyria-realtime-exp` producing 48,000 Hz, 16-bit stereo PCM WAV.
4. `export_stem_set` executes passes with fixed isolation prompts & flags:
   - `drums`: `f"{base_prompt} percussion and drum groove only, isolated drums"`, `mute_drums=False`, `mute_bass=True`
   - `bass`: `f"{base_prompt} isolated bassline only, no melody, no drums"`, `mute_drums=True`, `mute_bass=False`
   - `melody`: `f"{base_prompt} lead melody and harmonic chords only, atmospheric"`, `mute_drums=True`, `mute_bass=True`
   - `ambient` (optional): `f"{base_prompt} atmospheric ambient pad and texture only, no drums, no bass"`, `mute_drums=True`, `mute_bass=True`
5. When `crossfade_ms > 0`:
   - Enforce `crossfade_ms <= int((duration_seconds * 1000) / 4)` (rejects degenerate overlap).
   - Backend is requested for `duration_seconds + crossfade_ms / 1000.0` so the FFmpeg equal-power loop crossfade outputs **exact** `duration_seconds` (`round(duration_seconds * sample_rate)` frames), preserving frame-accurate sync across all stems in a set.

---

## 5. Global Constraints

- **Python & Packaging:** Python `>=3.11` (`pyproject.toml`, `src/` layout); minimal runtime dependencies (`pydantic`, `mcp`, `google-genai`); optional audio playback never imported at module load time.
- **No live network calls in test suite:** 100% of automated tests run offline and deterministically against `FakeLyriaBackend`, fake `MoodExtractor`, and fake/local `FFmpegRunner`; live Google API calls are isolated behind `GoogleGenAILyriaBackend`.
- **Single path to state:** CLI and MCP adapters perform zero validation/business logic of their own — they parse arguments into typed Request models, call `dispatch(...)`, and serialize the Result model or typed Error.
- **Trust boundaries & atomicity:**
  - All file reads/writes are strictly confined inside resolved `project_root` (blocking `../`, absolute path escape, symlink escape, and NUL bytes).
  - All generated files (`.wav`, `.mp3`, `.import`, `.tres`, `.gd`, `AGENTS.md`) are written atomically via temp file + `os.replace`.
  - `export_stem_set` stages all stems before committing; failure on any pass leaves zero orphaned stem files in the destination directory.
  - Subprocesses (`ffmpeg`) strictly use `shell=False` with explicit argv lists and bounded timeouts.
  - API keys (`GEMINI_API_KEY`, `GOOGLE_API_KEY`) are read only from environment and redacted from all logs, error messages, and outputs.
- **Non-destructive Godot integration:** Updating `.import` preserves existing `uid` and unrelated keys; updating `default_bus_layout.tres` preserves existing buses and appends `"Music"` only if absent; `AudioManager.gd` preserves the exact spec method signatures (`load_stem_track`, `set_combat_intensity`) while preventing overlapping tweens and null-resource crashes.
- **Verification gates:** `scripts/verify.sh` fails loudly on lint (`ruff`), typecheck (`mypy`), or any test failure — zero `|| true` fallbacks, zero silent skips, `>= 90%` line and `>= 85%` branch coverage on `src/ai_audio_pipeline/`.

---

## 6. Pre-Build Exhaustive Test Matrix

| ID | Dimension | Scenario & Input | Expected Outcome / Invariant | Tier | Target Test File & Function |
|---|---|---|---|---|---|
| TC-01 | **Happy Path** | `generate_music` with `lyria-3.5`, `wav`, `kind="bgm"`, `name="boss_arena"`, 2 PNG `image_paths` | Writes `assets/audio/music/bgm_boss_arena_full.wav` (44.1 kHz 16-bit stereo), writes `.import` with `edit/loop_mode=1`, returns `res://` path | `unit` / `integration` | `tests/unit/test_pipeline.py::test_generate_bgm_master_wav` |
| TC-02 | **Happy Path** | `generate_music` with `lyria-3-clip-preview`, `mp3`, `kind="loop"`, `name="forest_camp"`, `duration_seconds=30` | Writes `assets/audio/music/loop_forest_camp.mp3`, `.import` with `loop=true` | `unit` | `tests/unit/test_pipeline.py::test_generate_30s_loop_mp3` |
| TC-03 | **Happy Path** | `generate_music` with `kind="stinger"`, `name="victory_fanfare"` | Writes `assets/audio/sfx/stinger_victory_fanfare.wav`, `.import` with `edit/loop_mode=0` | `unit` | `tests/unit/test_pipeline.py::test_generate_stinger_no_loop` |
| TC-04 | **Happy Path** | `export_stem_set` (`cyber_chase`, 125 BPM, 30s, 1 concept art PNG) | Exports `_drums.wav`, `_bass.wav`, `_melody.wav` (48 kHz 16-bit stereo, 1,440,000 frames each), passes `verify_stem_sync`, writes `.import` + `default_bus_layout.tres` + `autoload/audio_manager.gd` | `integration` / `system` | `tests/integration/test_stem_workflow.py::test_export_stem_set_full_flow` |
| TC-05 | **Happy Path (Surface Parity)** | Every command in §4.1 invoked via Python API, CLI (`ai-audio ... --json`), and MCP server tool call | Identical structured JSON output, created files, and error codes across all 3 surfaces; parity test fails if any command misses a surface | `system` | `tests/system/test_surface_parity.py::test_all_commands_surface_parity` |
| TC-06 | **Boundary & Equivalence** | `image_paths` length `0`, `1`, `10` (accepted) vs `11` (rejected); `bpm` `40`, `240` vs `39`, `241`; `duration_seconds` `1.0`, `30.0`, `300.0` vs `0.0`, `30.1` (clip), `300.1` | Exact boundary acceptance; overflow raises `ValidationError` naming exact field | `unit` | `tests/unit/test_validation.py::test_numeric_and_collection_boundaries` |
| TC-07 | **Boundary & Equivalence** | `crossfade_ms` = `0` (disabled), `10`, `250`, `duration_ms // 4` (max) vs `duration_ms // 4 + 1` and `5001`; verify exact output frame count equals `round(duration_seconds * sample_rate)` | Output duration preserved to exact frame count; overflow raises `ValidationError` | `unit` / `integration` | `tests/integration/test_crossfade.py::test_crossfade_boundaries_and_frame_exactness` |
| TC-08 | **Boundary & Equivalence** | `name`/`track_id` length `1`, `64` vs `""`, `65`, uppercase, hyphens, spaces, Unicode, NUL byte `\x00` | Accepts strict `^[a-z][a-z0-9_]{0,63}$`; rejects all others with `ValidationError(field=...)` | `unit` | `tests/unit/test_validation.py::test_identifier_boundaries` |
| TC-09 | **Negative & Malformed** | Mismatched model/format (`lyria-3.5` + `mp3`, `lyria-3-clip-preview` + `wav`, `lyria-3-clip-preview` + `bgm`), missing image file, oversized image (`> 20 MiB`), invalid image extension | Raises `ValidationError` before calling backend (zero backend calls made) | `unit` | `tests/unit/test_validation.py::test_routing_and_image_negatives` |
| TC-10 | **Negative & Adversarial (Security)** | Path traversal (`../../etc/passwd`), absolute escape (`/tmp/evil.wav`), symlink pointing outside `project_root`, shell metacharacters (`; rm -rf /`, `$(whoami)`) in prompt/track_id/paths, secret leak check (`GEMINI_API_KEY` in error logs) | Raises `PathBoundaryError` / `ValidationError`; `ffmpeg` invoked with `shell=False`; API key never appears in exceptions, logs, or written files | `security` | `tests/security/test_trust_boundaries.py::test_path_injection_and_secret_redaction` |
| TC-11 | **Idempotency & State** | Re-running `configure_godot_import`, `ensure_music_bus`, `wire_godot_project`, `export_agent_rules` on pre-existing Godot files containing custom UIDs & SFX/Voice buses; re-running `generate_music` with `overwrite=False` vs `overwrite=True` | Existing UIDs and custom buses preserved verbatim; `overwrite=False` refuses clobber with `ValidationError`; `overwrite=True` replaces atomically; second wiring call is byte-identical | `integration` | `tests/integration/test_godot_idempotency.py::test_non_destructive_godot_patching` |
| TC-12 | **Concurrency & Contention** | Parallel `export_stem_set` / `wire_godot_project` calls across 8 worker tasks targeting distinct and identical `track_id`s | Distinct tracks complete with zero cross-contamination; colliding writes either serialize cleanly or raise deterministic conflict without corrupting WAV/TRES files | `stress` | `tests/stress/test_concurrency.py::test_parallel_stem_exports_and_bus_updates` |
| TC-13 | **Dependency Fault & Crash Recovery** | Injected faults in `FakeLyriaBackend`: Pass 2 timeout (`BackendTimeoutError`), Pass 3 connection drop (`BackendUnavailableError`), truncated/corrupt WAV bytes (`BackendResponseError`), 1-frame stem drift with `normalize_frames=False` (`StemSyncError`), FFmpeg non-zero exit/timeout (`CrossfadeError`), `play_live=True` without audio device (`AudioPlaybackUnavailableError`) | Typed error surfaced; zero partial/orphaned `.wav` or `.tmp` files left in target dir; existing valid files untouched | `torture` | `tests/torture/test_fault_injection.py::test_mid_batch_faults_and_rollback` |
| TC-14 | **Smoke & Boot** | Package imports cleanly without optional audio hardware or API keys; `ai-audio --help`, `lyria-mcp --help`, `scripts/verify.sh --list` | Exits `0` in `< 2 s` with expected subcommands/tools listed | `smoke` | `tests/smoke/test_cli_and_mcp_boot.py::test_boot_and_registration` |
| TC-15 | **Performance & Telemetry** | Batch 3-stem fake export (30s @ 48 kHz = 3 x 5.76 MB) + WAV sync check + Godot wiring; peak memory and latency measurement | Completes in `< 1.5 s` with peak traced allocation `< 64 MiB`; structured operation diagnostics emitted without secrets | `perf` | `tests/perf/test_pipeline_budgets.py::test_stem_batch_latency_and_memory` |

---

## 7. Tasks

### Task 1: Project Scaffold, `scripts/verify.sh`, Errors, Models & Path Boundary Validator
**Files:** create `pyproject.toml`, `.gitignore`, `README.md`, `scripts/verify.sh`, `src/ai_audio_pipeline/__init__.py`, `src/ai_audio_pipeline/errors.py`, `src/ai_audio_pipeline/models.py`, `src/ai_audio_pipeline/paths.py`, `tests/smoke/test_cli_and_mcp_boot.py`, `tests/unit/test_validation.py`, `tests/security/test_trust_boundaries.py`  
**Produces:** Installable package layout, composable `scripts/verify.sh`, all §4.2–4.3 contracts, `validate_identifier`, `resolve_project_path`, `resolve_audio_output_path`.
- [x] Write failing tests `TC-06`, `TC-08`, `TC-09`, `TC-10` (path containment & identifier cases), and smoke import test `TC-14` (expected: `ImportError` / missing validation rules).
- [x] Implement `pyproject.toml`, `.gitignore`, `scripts/verify.sh` (strict lint + mypy + auto-discovered tiered pytest, no `|| true`), `errors.py`, `models.py`, `paths.py`.
- [x] Verify: `scripts/verify.sh --quick` -> all smoke, unit, lint, mypy pass.

### Task 2: WAV Inspector, Frame Normalization & `verify_stem_sync`
**Files:** create `src/ai_audio_pipeline/wav_utils.py`, `tests/unit/test_wav_utils.py`, `tests/torture/test_fault_injection.py` (WAV corruption cases)  
**Produces:** `pcm_to_wav_bytes`, `inspect_wav`, `normalize_wav_frames`, `verify_stem_sync`, `atomic_write_bytes`.
- [x] Write failing tests covering valid 44.1 kHz/48 kHz stereo WAV inspection, corrupt/truncated headers (`BackendResponseError`), 1-frame drift detection (`StemSyncError`), deterministic trim/zero-pad normalization, and atomic write crash safety.
- [x] Implement `wav_utils.py` using stdlib `wave` + temp-file `os.replace`.
- [x] Verify: `scripts/verify.sh --only unit:test_wav_utils` and `scripts/verify.sh --quick` -> pass.

### Task 3: Backend Protocols, `FakeLyriaBackend` & `GoogleGenAILyriaBackend`
**Files:** create `src/ai_audio_pipeline/backends/__init__.py`, `src/ai_audio_pipeline/backends/base.py`, `src/ai_audio_pipeline/backends/fake.py`, `src/ai_audio_pipeline/backends/google_genai.py`, `src/ai_audio_pipeline/backends/mood.py`, `src/ai_audio_pipeline/backends/playback.py`, `tests/unit/test_backends.py`  
**Produces:** §4.4 protocols, deterministic `FakeLyriaBackend` (44.1 kHz WAV, 48 kHz PCM, MP3 bytes, configurable fault injection per call), `GoogleGenAILyriaBackend` (secret-safe env lookup, bounded timeouts), `NullLiveAudioPlayer` / lazy playback adapter.
- [x] Write failing tests covering deterministic audio synthesis, fault injection (timeout, unavailable, corrupt payload), missing API key handling without leaking secrets, and `play_live=True` on headless systems (`AudioPlaybackUnavailableError`).
- [x] Implement backend modules.
- [x] Verify: `scripts/verify.sh --only unit:test_backends` and `scripts/verify.sh --quick` -> pass.

### Task 4: FFmpeg Seamless Loop-Point Crossfader (`audio_fx.py`)
**Files:** create `src/ai_audio_pipeline/audio_fx.py`, `tests/integration/test_crossfade.py`  
**Produces:** `SubprocessFFmpegRunner`, `crossfade_wav_loop(input_path, output_path, crossfade_ms, target_duration_seconds, runner)` enforcing `shell=False`, strict numeric filtergraph parameters, exact output frame count, and atomic replacement.
- [x] Write failing tests `TC-07` (boundary `crossfade_ms`, exact output frame count with real local `ffmpeg`, and fake-runner failure/timeout raising `CrossfadeError` without partial output).
- [x] Implement `audio_fx.py`.
- [x] Verify: `scripts/verify.sh --only integration:test_crossfade` -> pass.

### Task 5: Core Pipeline Operations & Uniform Command Dispatcher
**Files:** create `src/ai_audio_pipeline/core/__init__.py`, `src/ai_audio_pipeline/core/pipeline.py`, `src/ai_audio_pipeline/core/dispatcher.py`, `tests/unit/test_pipeline.py`, `tests/integration/test_stem_workflow.py`, `tests/torture/test_fault_injection.py`, `tests/perf/test_pipeline_budgets.py`, `tests/stress/test_concurrency.py`  
**Produces:** `PipelineContext`, `dispatch(request, ctx)` implementing `generate_music`, `stream_realtime_music`, `export_stem_set` (staged atomic 3-pass export with `MoodExtractor` + optional crossfade + `verify_stem_sync` + rollback on failure), `verify_stem_sync`, `crossfade_loop`.
- [x] Write failing tests `TC-01`..`TC-04`, `TC-12`, `TC-13`, `TC-15`.
- [x] Implement `core/pipeline.py` and `core/dispatcher.py`.
- [x] Verify: `scripts/verify.sh --tier smoke,unit,integration,perf,stress,torture` -> pass.

### Task 6: Godot 4 Engine Integration (`.import`, Bus Layout, `AudioManager.gd`, `AGENTS.md`)
**Files:** create `src/ai_audio_pipeline/godot/__init__.py`, `src/ai_audio_pipeline/godot/importer.py`, `src/ai_audio_pipeline/godot/bus_layout.py`, `src/ai_audio_pipeline/godot/templates.py`, `src/ai_audio_pipeline/godot/wiring.py`, `tests/unit/test_godot_emitters.py`, `tests/integration/test_godot_idempotency.py`  
**Produces:** Non-destructive `.import` patcher (`edit/loop_mode=1` for looping WAV, `edit/loop_mode=0` for stingers, `loop=true` for MP3/Ogg), idempotent `default_bus_layout.tres` `"Music"` bus patcher, `autoload/audio_manager.gd` template (preserving exact Spec §2 signatures + active tween cancellation + missing-stem `push_error` guard + `clampi`), `AGENTS.md`/`CLAUDE.md`/`.cursorrules` emitter, and `wire_godot_project` wired into `core/dispatcher.py`.
- [x] Write failing tests `TC-11` (fresh creation, UID preservation, custom bus preservation, `AudioManager.gd` signature/tween-guard assertions, optional `project.godot` `[autoload]` idempotency).
- [x] Implement `godot/` modules and register commands in `core/dispatcher.py`.
- [x] Verify: `scripts/verify.sh --only unit:test_godot_emitters integration:test_godot_idempotency` -> pass.

### Task 7: Thin CLI (`ai-audio`), `google-lyria` MCP Server (`lyria_mcp.py`) & Surface Parity Gate
**Files:** create `src/ai_audio_pipeline/cli.py`, `src/ai_audio_pipeline/mcp_server.py`, `lyria_mcp.py` (thin root shim re-exporting/running `ai_audio_pipeline.mcp_server`), `tests/system/test_surface_parity.py`, update `tests/smoke/test_cli_and_mcp_boot.py` and `README.md`  
**Produces:** Complete CLI + MCP server adapters delegating 100% of behavior to `core/dispatcher.py`, structured JSON CLI mode (`--json`), MCP tool schemas matching §4.1, and automated surface parity test proving every `CommandName` is wired on CLI, MCP, and Python API.
- [x] Write failing tests `TC-05` (table-driven parity matrix across Python API, CLI, and MCP) and complete `TC-14` (`ai-audio --help`, `lyria-mcp --help`).
- [x] Implement `cli.py`, `mcp_server.py`, `lyria_mcp.py`, and finalize `README.md` with verified quickstart commands.
- [x] Verify full tiered suite & coverage gate: `scripts/verify.sh` -> PASS all stages, `>= 90%` line / `>= 85%` branch coverage.

---

## 8. Threat & Failure Model

| Threat / Failure Mode | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Path traversal (`../`) or symlink escape in `track_id`, `name`, `output_path`, or `image_paths` | High | High | Strict `snake_case` regex on IDs + `Path.resolve()` containment check against `project_root` in `paths.py`; rejects symlinks resolving outside root (`PathBoundaryError`). |
| Command/filter injection via FFmpeg invocation | Med | High | `subprocess.run(argv, shell=False, timeout=...)` only; `crossfade_ms` validated as bounded `int` before filtergraph formatting. |
| API key leakage (`GEMINI_API_KEY`/`GOOGLE_API_KEY`) into logs, MCP errors, or generated Godot files | Med | High | Env-only lookup in `GoogleGenAILyriaBackend`; centralized error redactor strips key patterns; tested in `tests/security/`. |
| Mid-batch API timeout/failure during 3-pass `export_stem_set` | High | Med | Stage all stems in temp directory; commit atomically via `os.replace` only after all passes & `verify_stem_sync` succeed; cleanup temp dir in `finally`. |
| Frame-count drift across stems (or after FFmpeg crossfading) breaking `AudioStreamSynchronized` | High | Med | Request `duration_seconds + crossfade_ms/1000` when crossfading; inspect actual WAV headers via stdlib `wave`; trim/zero-pad deterministically (`normalize_frames=True`) or raise `StemSyncError` (`normalize_frames=False`). |
| Clobbering Godot `.import` UIDs or user's custom audio buses in `default_bus_layout.tres` | Med | High | Section-aware non-destructive INI/TRES patching preserving UIDs, hashes, and existing bus indices; atomic writes; idempotency tests in `TC-11`. |
| Overlapping `AudioManager.gd` fade tweens on rapid combat state changes | High | Low | Track `_active_tween` in emitted `AudioManager.gd`, call `_active_tween.kill()` before starting new fade, and handle `fade_time <= 0.0` synchronously. |
| Headless crash when `play_live=True` or optional audio libs absent | Med | Med | Lazy-loaded `LiveAudioPlayer` seam; `play_live=False` default has zero audio-device imports; raises `AudioPlaybackUnavailableError` cleanly when unavailable. |
| Memory exhaustion from huge images or runaway realtime stream | Med | High | Hard caps: `<= 10` images, `<= 20 MiB`/image, `<= 300 s` duration, `<= 200 MiB` PCM cap, explicit client & subprocess timeouts. |

---

## 9. Verification Plan

Post-build verification commands (all executed locally per `running-local-ci`):

```bash
# Fast pre-commit gate (lint + mypy + smoke + unit)
scripts/verify.sh --quick

# Pre-phase functional + security gate
scripts/verify.sh --tier lint,smoke,unit,integration,system,security

# Full 8-tier post-build gate
scripts/verify.sh

# Coverage ratchet (>= 90% line, >= 85% branch on src/ai_audio_pipeline)
pytest -q -rs --cov=ai_audio_pipeline --cov-branch --cov-fail-under=90 tests/
ruff check .
mypy src tests
```

Expected results:
- `scripts/verify.sh` exits `0` and prints `PASS N/N <secs>s` with `0` failures and `0` silent skips across all tiers (`lint`, `smoke`, `unit`, `integration`, `system`, `perf`, `stress`, `torture`, `security`).
- `ruff check .` exits `0` with zero warnings.
- `mypy src tests` exits `0` with zero errors.
- Coverage gate passes `>= 90%` line and `>= 85%` branch coverage.
