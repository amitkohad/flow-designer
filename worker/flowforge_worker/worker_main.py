"""Run the Flowforge Temporal Worker (interpreter Workflow + Activities)."""

from __future__ import annotations

import asyncio
import sys

from temporalio.worker import Worker

from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    load_temporal_config,
)
from flowforge_worker.activities import (
    complete_human_task_activity,
    create_human_task_activity,
    durable_noop_activity,
    http_request_activity,
    noop_activity,
    notify_activity,
)
from flowforge_worker.workflows import FlowforgeFlow


async def run_worker() -> None:
    cfg = load_temporal_config()
    client = await connect_temporal_client(cfg)
    worker = Worker(
        client,
        task_queue=cfg.task_queue,
        workflows=[FlowforgeFlow],
        activities=[
            noop_activity,
            durable_noop_activity,
            http_request_activity,
            create_human_task_activity,
            complete_human_task_activity,
            notify_activity,
        ],
    )
    print(
        f"Flowforge Worker listening task_queue={cfg.task_queue} "
        f"namespace={cfg.namespace}",
        flush=True,
    )
    await worker.run()


def main() -> None:
    try:
        asyncio.run(run_worker())
    except TemporalConfigError as exc:
        print(f"Temporal config error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
