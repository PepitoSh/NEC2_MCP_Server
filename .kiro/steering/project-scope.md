# Project Scope

This repository develops the **NEC2 MCP server** — a standalone Model Context Protocol server wrapping the NEC2 electromagnetic simulation engine.

## Boundaries

- This server is the core simulation engine of a separate AI-driven online antenna designer/simulator (different project/repo).
- The MCP server produces .nec design files **only on explicit request** via `save_model(format="nec")`. It never auto-saves or auto-persists results.
- Storage, persistence, design libraries, visibility/access control, user authentication, and session management are **not** concerns of this server. They belong to the consuming application.
- `NEC2_MCP_SERVER.md` and `NEC2_MCP_SERVER_ROADMAP.md` are reference documents from the consuming project, kept here for context but maintained upstream.

## Responsibilities of this server

1. Create antenna models from structured input (`create_antenna_model`)
2. Run NEC2 simulations at specified frequencies (`run_simulation`)
3. Return impedance/SWR data (`get_impedance`)
4. Return radiation pattern data (`get_radiation_pattern`)
5. Save the current model in native JSON or NEC format on request (`save_model`)
6. Load a model from native JSON or NEC format (`load_model`)
7. Compute beamwidth from existing pattern data (`get_beamwidth`) — Phase 2
8. Generate impedance/SWR plots as SVG/PNG (`plot_impedance`) — Phase 2
9. Generate radiation pattern plots as SVG/PNG/3D HTML (`plot_radiation_pattern`) — Phase 2
10. Visualize antenna wire geometry in interactive 3D (`plot_geometry`) — Phase 2
11. Optimize a single antenna parameter against a target metric (`optimize_antenna`) — Phase 2

## What this server does NOT do

- Persist models to disk or database
- Manage multiple models simultaneously
- Handle user authentication or authorization
- Provide file storage or a design library
- Auto-export or auto-save anything
- Provide antenna templates or design formulas (that's the consuming app's knowledgebase)
