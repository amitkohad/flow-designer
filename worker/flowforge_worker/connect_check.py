"""Worker-side Temporal Cloud connect check (A2). Fail loud without creds."""

from __future__ import annotations

import asyncio
import sys

from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    load_temporal_config,
)


async def _run() -> int:
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        print(f"Temporal config error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Temporal connection failed: {exc}", file=sys.stderr)
        return 1

    print("temporal_connected=True")
    print(f"namespace={client.namespace}")
    print(f"auth_mode={cfg.auth_mode.value}")
    print(f"task_queue={cfg.task_queue}")
    print(
        "Worker Cloud auth OK. Interpreter Workflow registration is A4."
    )
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(_run()))


if __name__ == "__main__":
    main()
