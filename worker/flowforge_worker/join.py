"""Join policy barrier for Split/Merge interpreter (C5 / US5).

Pure decision helpers stay free of Temporal I/O so policy matrix tests can
run without a Worker. Workflow code uses asyncio.wait (+ timeout kwarg) for
enforcement — asyncio.wait_for is not Temporal-sandbox safe.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Literal

from flowforge_ir.join_policy import normalize_join_policy
from flowforge_ir.schema import (
    JOIN_POLICY_N_OF_M,
    JOIN_POLICY_WAIT_ALL,
    JOIN_POLICY_WAIT_ANY,
)

BranchStatus = Literal["success", "failed", "timeout", "cancelled"]


@dataclass(frozen=True)
class BranchOutcome:
    branch_id: str
    status: BranchStatus
    error: str | None = None
    steps: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class JoinResult:
    status: Literal["completed", "failed", "timeout"]
    outcomes: tuple[BranchOutcome, ...]
    reason: str | None = None


def parse_join_policy(raw: Any) -> dict[str, object]:
    return normalize_join_policy(raw)


def _counts_as_success(outcome: BranchOutcome, *, ignore_failures: bool) -> bool:
    if outcome.status == "success":
        return True
    if ignore_failures and outcome.status in {"failed", "timeout"}:
        return True
    return False


def join_satisfied(
    policy: dict[str, object],
    *,
    m: int,
    outcomes: list[BranchOutcome],
) -> bool:
    """Return True when enough branches have completed for the join mode."""
    mode = str(policy.get("mode") or JOIN_POLICY_WAIT_ALL)
    ignore = bool(policy.get("ignore_failures"))
    successes = sum(
        1 for o in outcomes if _counts_as_success(o, ignore_failures=ignore)
    )
    completed = len(outcomes)

    if mode == JOIN_POLICY_WAIT_ANY:
        return successes >= 1
    if mode == JOIN_POLICY_N_OF_M:
        n = policy.get("n_of_m")
        need = int(n) if isinstance(n, int) and n >= 1 else m
        return successes >= need
    # wait_all
    return completed >= m and successes >= m


def should_fail_fast(policy: dict[str, object], outcome: BranchOutcome) -> bool:
    if not bool(policy.get("fail_fast")):
        return False
    if bool(policy.get("ignore_failures")):
        return False
    return outcome.status in {"failed", "timeout"}


async def run_join(
    branch_runners: dict[str, Awaitable[BranchOutcome]],
    policy: dict[str, object],
) -> JoinResult:
    """
    Race branch awaitables under Wait all / Wait any / N of M with
    Fail fast, Ignore failures, and optional timeouts.

    Overall timeout is a hard stop (cancels remaining). Per-branch timeout
    wraps each runner independently via asyncio.wait(timeout=...).
    """
    m = len(branch_runners)
    if m == 0:
        return JoinResult(
            status="failed",
            outcomes=(),
            reason="join has zero inbound branches",
        )

    per_branch = policy.get("per_branch_timeout_seconds")
    overall = policy.get("overall_timeout_seconds")
    per_branch_s = float(per_branch) if isinstance(per_branch, (int, float)) else None
    overall_s = float(overall) if isinstance(overall, (int, float)) else None

    async def _wrap(branch_id: str, runner: Awaitable[BranchOutcome]) -> BranchOutcome:
        task = asyncio.ensure_future(runner)
        try:
            if per_branch_s is None:
                return await task
            done, pending = await asyncio.wait({task}, timeout=per_branch_s)
            if pending:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                return BranchOutcome(
                    branch_id=branch_id,
                    status="timeout",
                    error=f"per-branch timeout ({per_branch_s}s)",
                )
            return task.result()
        except asyncio.CancelledError:
            return BranchOutcome(branch_id=branch_id, status="cancelled")
        except Exception as exc:  # noqa: BLE001 — branch failure → join decision
            return BranchOutcome(
                branch_id=branch_id,
                status="failed",
                error=str(exc),
            )

    tasks: dict[asyncio.Task[BranchOutcome], str] = {}
    for branch_id, runner in branch_runners.items():
        task = asyncio.create_task(_wrap(branch_id, runner))
        tasks[task] = branch_id

    outcomes: list[BranchOutcome] = []
    pending: set[asyncio.Task[BranchOutcome]] = set(tasks)
    # Wall-clock budget for overall timeout (Temporal converts wait timeouts).
    remaining_overall = overall_s

    while pending:
        wait_kwargs: dict[str, Any] = {"return_when": asyncio.FIRST_COMPLETED}
        if remaining_overall is not None:
            wait_kwargs["timeout"] = remaining_overall

        loop = asyncio.get_event_loop()
        started = loop.time()
        done, pending = await asyncio.wait(pending, **wait_kwargs)
        if remaining_overall is not None:
            remaining_overall = max(0.0, remaining_overall - (loop.time() - started))

        if not done:
            # Overall timeout fired with no branch completion this tick.
            await _cancel_pending(pending)
            return JoinResult(
                status="timeout",
                outcomes=tuple(outcomes),
                reason=f"overall join timeout ({overall_s}s)",
            )

        for task in done:
            outcome = task.result()
            outcomes.append(outcome)
            if should_fail_fast(policy, outcome):
                await _cancel_pending(pending)
                return JoinResult(
                    status="failed",
                    outcomes=tuple(outcomes),
                    reason=(
                        f"fail fast on branch '{outcome.branch_id}': "
                        f"{outcome.error or outcome.status}"
                    ),
                )
            if join_satisfied(policy, m=m, outcomes=outcomes):
                await _cancel_pending(pending)
                return JoinResult(
                    status="completed",
                    outcomes=tuple(outcomes),
                )

    return JoinResult(
        status="failed",
        outcomes=tuple(outcomes),
        reason="join policy not satisfied after all branches finished",
    )


async def _cancel_pending(pending: set[asyncio.Task[BranchOutcome]]) -> None:
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
