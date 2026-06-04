# Kirograph Tools Preference

This project has a `.kirograph` directory with an indexed code graph. Always prefer kirograph MCP tools over raw file reads and grep when exploring or understanding the codebase.

## Tool Selection Priority

1. **kirograph_context** — Use as the first step when starting a new task or investigating a feature area. It returns entry points, related symbols, and code snippets in one call.
2. **kirograph_search** — Use for quick symbol lookups by name instead of grep.
3. **kirograph_callers / kirograph_callees** — Use to trace call chains instead of manually reading files.
4. **kirograph_impact** — Use before making changes to understand blast radius.
5. **kirograph_architecture** — Use to orient on high-level structure (packages, layers).
6. **kirograph_node** — Use to get details and source code for a specific symbol.
7. **kirograph_exec** — Use for shell commands (git, dotnet build, npm) to get token-optimized output.
8. **kirograph_mem_search / kirograph_mem_store** — Use to recall past decisions and store new ones.
9. **kirograph_docs_search / kirograph_docs_toc** — Use to search project documentation.

## When to Fall Back to Regular Tools

- When you need to edit files (kirograph is read-only).
- When you need exact line ranges for a targeted str_replace.
- When kirograph tools return no results (e.g., the file isn't indexed).
- When reading non-code files (configs, JSON, YAML) that aren't in the graph.

## Key Principles

- Never read an entire file just to find a function — use kirograph_search or kirograph_node instead.
- Never grep across the codebase — use kirograph_context with a task description.
- Prefer kirograph_exec over raw execute_pwsh for build/test commands to save tokens.
- Store important decisions with kirograph_mem_store so they persist across sessions.
