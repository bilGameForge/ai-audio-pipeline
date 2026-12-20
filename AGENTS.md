# AGENTS.md

## Engineering skills
This repo uses `swe-skills-2` (`~/.agents/skills` / `.agents/skills`, 85 skills). Start with `using-swe-skills` (`/eng <task>`) to pick 1–3 relevant skills (`planning-with-contracts`, `designing-exhaustive-test-cases`, `layered-verification-gates`, `running-agents-in-cvm`, `using-local-tool-registry`).

## Local Tool Registry & `build-tooling` Discovery
Always discover existing local VMs, sandboxes, and cross-platform build tooling before writing throwaway harnesses:

```bash
# Local tool registry (swe-skills-2)
python3 ~/src/swe-skills-2/scripts/tool-registry.py recommend --task "<task>"
python3 ~/src/swe-skills-2/scripts/tool-registry.py show cvm
python3 ~/src/swe-skills-2/scripts/tool-registry.py show build-tooling
python3 ~/src/swe-skills-2/scripts/tool-registry.py update

# Cross-platform build host & checkout locator
build-tooling probe
build-tooling targets
build-tooling where cvm          # fallback: ~/src/tools/build-tooling/bin/build-tooling
```
- `build-tooling` checkout: `~/src/tools/build-tooling` (`git@github.com:bsommers/build-tooling.git`, `https://github.com/bsommers/build-tooling`)

## `cvm` Sandbox Runner (Local & Remote)
- **Local checkout:** `~/src/ai/projects/cvm` (entrypoint: `~/src/ai/projects/cvm/cvm`)
- **Remote:** `git@github.com:bsommers/cvm.git` (`https://github.com/bsommers/cvm`)
- **If missing locally:** `git clone git@github.com:bsommers/cvm.git ~/src/ai/projects/cvm`
- **Refresh only when clean:** check `git -C ~/src/ai/projects/cvm status -sb` before `pull --ff-only`.
- **Headless sandbox runs:** follow `running-agents-in-cvm` — pass `--dir <project> --out <new-dir> --network <policy>` (and `--budget` for Claude); never point `--out` at the source tree or expose secrets.

## Credentials & Security
- Live Google GenAI/Lyria keys resolve lazily from `GEMINI_API_KEY` / `GOOGLE_API_KEY` env vars, then `AI_AUDIO_CREDENTIALS_FILE`, `$XDG_CONFIG_HOME/audio-build/credentials.toml`, or `~/.config/audio-build/credentials.toml`.
- Never print, log, or commit API keys; never pass `--dir` containing secrets to `cvm`.
- Ask before push, tag, publish, delete, or writes outside this repo.

## Gate Commands
```bash
# fast gate (lint + mypy + smoke + unit)
scripts/verify.sh --quick

# full 8-tier gate (lint, smoke, unit, integration, system, perf, stress, torture, security)
scripts/verify.sh

# coverage, lint & typecheck
.venv/bin/pytest -q -rs --cov=ai_audio_pipeline --cov-branch --cov-fail-under=90 tests/
.venv/bin/ruff check .
.venv/bin/mypy src tests
```

## Keep the Game Factory Handbook current

This repo is part of the Game Factory ecosystem, documented in the [Game Factory Handbook](https://github.com/bsommers/game-factory-handbook). When you change this repo's **purpose, CLI or entry points, status (for example released, published, renamed, made private), or its integration with other ecosystem repos**, update this repo's page in the handbook (`handbook/02-repos/<repo-id>.md`) and its entry in `catalog/repos.json`, in the same working session, and note it in your checkpoint. If you cannot edit the handbook from here, write the needed change in your checkpoint or hand-off under "Handbook update needed" so the orchestrator applies it. New repos: add a catalog entry, a page, and the README backlink (see the handbook's `docs/BACKLINK.md`). Never put secrets, build-host names or home-directory paths in handbook pages.
