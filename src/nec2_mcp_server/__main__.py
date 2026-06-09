"""Allow running the NEC2 MCP Server as a module: python -m nec2_mcp_server.

Wraps the main event loop with top-level exception handling so that any
unexpected crash is logged to stderr before the process exits. This makes
diagnosing ClosedResourceError and similar issues on the client side much
easier — the parent process can read stderr for the cause of death.
"""

from __future__ import annotations

import sys
import traceback


def main() -> None:
    """Run the MCP server with top-level crash protection."""
    try:
        from .server import mcp

        mcp.run()
    except KeyboardInterrupt:
        # Clean shutdown on Ctrl+C — no traceback needed.
        pass
    except SystemExit as e:
        # Re-raise so the exit code propagates correctly.
        raise
    except BaseException as e:
        # Catch *everything* else (including things like MemoryError,
        # GeneratorExit, asyncio.CancelledError, etc.) and log before dying.
        print(
            f"\n[nec2-mcp-server] FATAL: unhandled exception — server is exiting.\n"
            f"  Type: {type(e).__name__}\n"
            f"  Message: {e}\n",
            file=sys.stderr,
            flush=True,
        )
        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        sys.exit(1)


main()
