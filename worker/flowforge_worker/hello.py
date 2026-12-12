"""Runnable Worker hello stub — offline identity (no Cloud required)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerShellInfo:
    """Placeholder identity for the Worker package shell."""

    name: str = "flowforge-worker"
    version: str = "0.1.0"
    temporal_connected: bool = False
    note: str = (
        "Offline hello stub. For Temporal Cloud auth wiring run "
        "`./scripts/check-temporal-worker.sh` (A2). Interpreter Workflow "
        "registration is A4."
    )


def describe() -> WorkerShellInfo:
    return WorkerShellInfo()


def main() -> None:
    info = describe()
    print(f"{info.name} {info.version}")
    print(f"temporal_connected={info.temporal_connected}")
    print(info.note)


if __name__ == "__main__":
    main()
