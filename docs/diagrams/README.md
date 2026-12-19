# Architecture & Flow Diagrams

Visual catalog for `ai-audio-pipeline` covering system boundaries, command dispatch,
generate/stem execution flows, and Godot 4 project storage/trust boundaries.

## Diagram Catalog

| File | Format | Scope | Target Audience |
| :--- | :--- | :--- | :--- |
| [ascii_architecture.txt](./ascii_architecture.txt) | ASCII | 3-panel overview: System Architecture, Generate/Stem Flow, Godot Storage Layout | Terminal / CLI / SSH |
| [architecture.mmd](./architecture.mmd) | Mermaid (`flowchart TD`) | Surfaces, Core dispatcher/pipeline, Backends, GenAI `v1alpha`, Godot emitters | GitHub / VS Code / Docs |
| [execution_flow.mmd](./execution_flow.mmd) | Mermaid (`sequenceDiagram`) | End-to-end `generate_music` and `export_stem_set` sequences | Engineers / Reviewers |
| [stem_pipeline_state.mmd](./stem_pipeline_state.mmd) | Mermaid (`stateDiagram-v2`) | `export_stem_set` temp-staging, frame sync, atomic commit, and typed error states | Reliability / QA |
| [architecture.drawio](./architecture.drawio) | draw.io XML | Layered component diagram with active vs. retired GenAI nodes | Architecture Review |
| [execution_flow.drawio](./execution_flow.drawio) | draw.io XML | Swimlane/step flow for `generate_music` and `export_stem_set` | Onboarding / Design |
| [storage_and_trust.drawio](./storage_and_trust.drawio) | draw.io XML | Path confinement (`project_root`), secret redaction, and Godot artifact tree | Security / Godot Integration |

## Viewing Instructions

- **Terminal:** Read `ascii_architecture.txt` directly (`cat docs/diagrams/ascii_architecture.txt` or `less -S`). All lines are pure ASCII and `<= 100` columns wide.
- **VS Code / GitHub:** GitHub renders `.mmd` files natively inside Markdown previews or when opened directly. In VS Code, install the *Markdown Preview Mermaid Support* or *Mermaid Editor* extension.
- **diagrams.net (draw.io):** Open any `.drawio` file in [app.diagrams.net](https://app.diagrams.net/), the draw.io desktop app, or the VS Code *Draw.io Integration* extension.
