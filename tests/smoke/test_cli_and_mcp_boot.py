"""TC-14 smoke tests for package boot, verify.sh discovery, and thin CLI surface."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import ai_audio_pipeline
from ai_audio_pipeline import EXIT_CODES, CommandName

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_AUDIO_BIN = Path(sys.executable).parent / "ai-audio"


def test_boot_and_registration() -> None:
    """Package imports cleanly without optional audio hardware or API keys."""
    assert ai_audio_pipeline.__version__ == "0.1.0"
    assert len(ai_audio_pipeline.CommandName) == 9

    res = subprocess.run(
        [str(REPO_ROOT / "scripts/verify.sh"), "--list"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert res.returncode == 0
    assert "lint\tlint" in res.stdout
    assert "smoke:test_cli_and_mcp_boot\tsmoke" in res.stdout


def test_cli_commands_mapping_complete() -> None:
    """CLI_COMMANDS covers every CommandName enum member."""
    from ai_audio_pipeline.cli import CLI_COMMANDS

    assert set(CLI_COMMANDS.keys()) == set(CommandName)
    for cmd_name, cmd_path in CLI_COMMANDS.items():
        assert isinstance(cmd_path, tuple)
        assert len(cmd_path) >= 1, f"Empty CLI path for {cmd_name}"
        assert all(isinstance(part, str) and part for part in cmd_path)


def test_cli_entrypoint_help_and_subcommands_help() -> None:
    """ai-audio --help and every subcommand --help exit cleanly with code 0."""
    from ai_audio_pipeline.cli import CLI_COMMANDS, main

    cli_cmd = str(AI_AUDIO_BIN) if AI_AUDIO_BIN.exists() else sys.executable
    args = (
        [cli_cmd, "--help"]
        if AI_AUDIO_BIN.exists()
        else [cli_cmd, "-m", "ai_audio_pipeline.cli", "--help"]
    )
    res = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert res.returncode == 0
    assert "generate-music" in res.stdout
    assert "godot" in res.stdout

    for cmd_path in [*CLI_COMMANDS.values(), ("godot",)]:
        with pytest.raises(SystemExit) as exc_info:
            main([*cmd_path, "--help"])
        assert exc_info.value.code == 0


async def test_mcp_entrypoint_help_and_tools_registered() -> None:
    """lyria-mcp --help, lyria_mcp.py --help, and MCP_TOOL_NAMES registration pass cleanly."""
    from ai_audio_pipeline.core.pipeline import default_context
    from ai_audio_pipeline.mcp_server import MCP_TOOL_NAMES, create_mcp_server

    assert MCP_TOOL_NAMES == {c.value for c in CommandName}
    server = create_mcp_server(default_context(fake=True))
    tools = await server.list_tools()
    assert {t.name for t in tools} == MCP_TOOL_NAMES

    lyria_bin = Path(sys.executable).parent / "lyria-mcp"
    args = (
        [str(lyria_bin), "--help"]
        if lyria_bin.exists()
        else [sys.executable, "-m", "ai_audio_pipeline.mcp_server", "--help"]
    )
    res_bin = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert res_bin.returncode == 0
    assert "google lyria" in res_bin.stdout.lower()

    res_shim = subprocess.run(
        [sys.executable, str(REPO_ROOT / "lyria_mcp.py"), "--help"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert res_shim.returncode == 0
    assert "google lyria" in res_shim.stdout.lower()


def test_cli_global_flags_before_and_after_subcommand(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--json and --fake work both before and after the subcommand."""
    from ai_audio_pipeline.cli import main

    rc1 = main(
        [
            "--json",
            "--fake",
            "generate-music",
            "--project-root",
            str(tmp_path),
            "--prompt",
            "upbeat chip tune",
            "--name",
            "theme_before",
            "--duration-seconds",
            "2.0",
        ]
    )
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["model"] == "lyria-3.5"
    assert Path(out1["output_path"]).exists()

    rc2 = main(
        [
            "generate-music",
            "--project-root",
            str(tmp_path),
            "--prompt",
            "upbeat chip tune",
            "--name",
            "theme_after",
            "--duration-seconds",
            "2.0",
            "--json",
            "--fake",
        ]
    )
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["model"] == "lyria-3.5"
    assert Path(out2["output_path"]).exists()


def test_cli_all_subcommands_roundtrip_fake(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """All CLI subcommands parse args, dispatch, and serialize valid JSON results."""
    from ai_audio_pipeline.cli import main

    # 1. stream-realtime
    rc = main(
        [
            "--json",
            "--fake",
            "stream-realtime",
            "--project-root",
            str(tmp_path),
            "--track-id",
            "battle_solo",
            "--layer",
            "drums",
            "--prompt",
            "driving percussion",
            "--bpm",
            "120",
            "--duration-seconds",
            "1.0",
        ]
    )
    assert rc == 0
    stream_out = json.loads(capsys.readouterr().out)
    assert stream_out["track_id"] == "battle_solo"
    assert stream_out["layer"] == "drums"

    # 2. export-stems
    rc = main(
        [
            "--json",
            "--fake",
            "export-stems",
            "--project-root",
            str(tmp_path),
            "--track-id",
            "battle_set",
            "--style-prompt",
            "orchestral action",
            "--bpm",
            "130",
            "--duration-seconds",
            "1.0",
            "--layers",
            "drums,bass,melody",
        ]
    )
    assert rc == 0
    stems_out = json.loads(capsys.readouterr().out)
    assert stems_out["track_id"] == "battle_set"
    assert stems_out["sync_report"]["in_sync"] is True

    # 3. verify-sync
    rc = main(
        [
            "--json",
            "verify-sync",
            "--project-root",
            str(tmp_path),
            "--track-id",
            "battle_set",
            "--expected-duration-seconds",
            "1.0",
            "--layers",
            "drums,bass,melody",
        ]
    )
    assert rc == 0
    sync_out = json.loads(capsys.readouterr().out)
    assert sync_out["in_sync"] is True

    # 4. godot import-config (--no-loop)
    rc = main(
        [
            "godot",
            "import-config",
            "--project-root",
            str(tmp_path),
            "--audio-path",
            stream_out["output_path"],
            "--no-loop",
            "--json",
        ]
    )
    assert rc == 0
    imp_out = json.loads(capsys.readouterr().out)
    assert imp_out["loop_enabled"] is False

    # 5. godot ensure-bus
    rc = main(
        [
            "--json",
            "godot",
            "ensure-bus",
            "--project-root",
            str(tmp_path),
            "--bus-name",
            "Music",
        ]
    )
    assert rc == 0
    bus_out = json.loads(capsys.readouterr().out)
    assert bus_out["bus_name"] == "Music"

    # 6. godot wire
    rc = main(
        [
            "--json",
            "godot",
            "wire",
            "--project-root",
            str(tmp_path),
            "--track-id",
            "battle_set",
            "--audio-path",
            stream_out["output_path"],
            "--overwrite-manager",
        ]
    )
    assert rc == 0
    wire_out = json.loads(capsys.readouterr().out)
    assert wire_out["audio_manager_written"] is True

    # 7. godot export-rules
    rc = main(
        [
            "--json",
            "godot",
            "export-rules",
            "--project-root",
            str(tmp_path),
            "--filename",
            "CLAUDE.md",
        ]
    )
    assert rc == 0
    rules_out = json.loads(capsys.readouterr().out)
    assert rules_out["written"] is True
    assert Path(rules_out["output_path"]).name == "CLAUDE.md"


def test_cli_crossfade_loop_request_building(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """crossfade-loop parses args into CrossfadeLoopRequest and prints exact JSON result."""
    from ai_audio_pipeline import CrossfadeLoopRequest, CrossfadeLoopResult, WavMetadata
    from ai_audio_pipeline import cli as cli_mod

    captured: list[object] = []

    def fake_dispatch(req: object, ctx: object = None) -> CrossfadeLoopResult:
        captured.append(req)
        out_path = tmp_path / "assets/audio/bgm/out.wav"
        return CrossfadeLoopResult(
            output_path=out_path,
            wav=WavMetadata(
                path=out_path,
                sample_rate=48000,
                channels=2,
                sample_width=2,
                frame_count=48000,
                duration_seconds=1.0,
            ),
            crossfade_ms=250,
        )

    monkeypatch.setattr(cli_mod, "dispatch_sync", fake_dispatch)
    rc = cli_mod.main(
        [
            "--json",
            "--fake",
            "crossfade-loop",
            "--project-root",
            str(tmp_path),
            "--input-path",
            "in.wav",
            "--output-path",
            "out.wav",
            "--crossfade-ms",
            "250",
            "--target-duration-seconds",
            "1.0",
            "--overwrite",
        ]
    )
    assert rc == 0
    assert len(captured) == 1
    req = captured[0]
    assert isinstance(req, CrossfadeLoopRequest)
    assert req.crossfade_ms == 250
    assert req.overwrite is True
    out = json.loads(capsys.readouterr().out)
    assert out["crossfade_ms"] == 250


def test_cli_error_handling_json_and_human(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AudioPipelineError and Pydantic ValidationError map to structured errors and exit codes."""
    from ai_audio_pipeline.cli import main

    # Pydantic ValidationError -> exit code 2 + JSON error on stderr
    rc_pydantic = main(
        [
            "--json",
            "--fake",
            "stream-realtime",
            "--project-root",
            str(tmp_path),
            "--track-id",
            "t1",
            "--layer",
            "drums",
            "--prompt",
            "test",
            "--bpm",
            "999",
        ]
    )
    assert rc_pydantic == 2
    err_payload = json.loads(capsys.readouterr().err)
    assert err_payload["error"]["code"] == "VALIDATION_ERROR"

    # AudioPipelineError (PathBoundaryError) with secret redaction -> exit code 3
    secret_path = "../AIzaSyD1234567890123456789012345"
    rc_boundary = main(
        [
            "--json",
            "godot",
            "import-config",
            "--project-root",
            str(tmp_path),
            "--audio-path",
            secret_path,
        ]
    )
    assert rc_boundary == EXIT_CODES["PATH_BOUNDARY_ERROR"]
    boundary_err = json.loads(capsys.readouterr().err)
    assert boundary_err["error"]["code"] == "PATH_BOUNDARY_ERROR"
    assert "AIza" not in json.dumps(boundary_err)

    # Human mode error on stderr
    rc_human = main(
        [
            "--fake",
            "generate-music",
            "--project-root",
            str(tmp_path),
            "--prompt",
            "test",
            "--name",
            "../bad_id",
        ]
    )
    assert rc_human == EXIT_CODES["VALIDATION_ERROR"]
    human_err = capsys.readouterr().err
    assert "VALIDATION_ERROR" in human_err
