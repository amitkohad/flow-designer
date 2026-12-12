"""Runnable Worker hello stub — no Temporal Server/Cloud connection (A2)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerShellInfo:
    """Placeholder identity for the Worker package shell."""

    name: str = "flowforge-worker"
    version: str = "0.1.0"
    temporal_connected: bool = False
    note: str = (
        "Interpreter Workflow registration and Temporal Cloud connect are A2/A4. "
        "This stub only proves the package is importable and runnable."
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
