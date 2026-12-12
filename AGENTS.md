# Agent guide — Flowforge Designer

## Purpose

Application repository for **Flowforge** Designer / platform UI and related runtime surfaces. Product brand is **Flowforge**. Specs live in `amitkohad/flow-forge-spec`.

## Platform stack

- **Workers / Activities:** Temporal **Python** SDK  
- **Designer / web:** **FastAPI + React** (not a TypeScript/Node-only designer backend)

## Backlog delivery workflow

When a backlog story is created or assigned for implementation:

1. **Backlog → Ready:** Add technical implementation details (approach, touchpoints, acceptance checks, risks), then move the story to **Ready**.
2. **Ready → In Progress:** Move to **In Progress** when implementation starts (branch / coding begins).
3. **In Progress → Review:** When implementation is done, open a PR and move the story to **Review**.
4. **Review → Done:** After review completes (approved / merged as appropriate), move the story to **Done**.

Keep board state aligned with git and PR status. If the board tool cannot be updated from this agent, comment the intended transition and continue the PR work.
