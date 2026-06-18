# reset_model

Reset the server to its initial empty state, freeing all resources.

## Purpose

Releases the native NEC2 engine context, clears all simulation results and model metadata. After this call the server is in the same state as immediately after startup — ready for a new `create_antenna_model` call without restarting the process.

Designed for pool managers that reuse long-lived MCP server processes across user sessions. Calling `reset_model` between sessions reclaims memory (the C++ moment-method matrix, simulation results, radiation patterns) without the cost of process teardown and respawn.

## Parameters

None.

## Preconditions

- None — can be called at any time, whether or not a model is loaded.

## Response

Success:
```json
{
  "success": true,
  "data": {
    "message": "Model reset. Server is ready for a new antenna model."
  }
}
```

## State After Reset

| Field | Value |
|-------|-------|
| `context` (PyNEC nec_context) | `None` — native C++ object freed |
| `simulation_results` | `None` |
| `model_metadata` | `None` |
| `model_input` | `None` |
| `native_metadata` | `None` |
| `comments` | `None` |
| `rp_call_count` | `0` |

## Memory Behavior

- The native PyNEC `nec_context` (which holds the O(N²) moment-method matrix) is explicitly deleted and garbage-collected immediately via `gc.collect()`.
- Python-side dataclass fields are set to `None`, making them eligible for normal GC.
- No disk I/O occurs — this is purely an in-memory operation.
- Typical memory reclaimed: 1–50 MB depending on model segment count.

## Example Usage (Pool Manager Pattern)

```
User A session ends
    → pool manager calls reset_model
    → server memory drops to idle baseline (~20 MB)
    → server returned to available pool

User B checks out server from pool
    → calls create_antenna_model (fresh start)
```

## When to Use vs. Alternatives

| Scenario | Recommended Action |
|----------|-------------------|
| Reclaim memory between user sessions | `reset_model` |
| Replace model within same session | `create_antenna_model` (implicitly replaces) |
| Recover from suspected native crash | Kill and respawn the process |
| Periodic hygiene after many models | Kill and respawn (prevents native memory fragmentation) |

## Limitations

- Does not kill or restart the process — if the NEC2 native library is in a corrupted state (e.g., after a segfault-adjacent condition), only a process restart can recover.
- Calling `reset_model` on an already-empty server is a no-op (succeeds immediately).
