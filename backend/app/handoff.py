"""The shared response envelope every agent returns (see docs/agent_handoffs.md).

A failed request is returned as an HTTP error with a `detail` message, so an
envelope only ever has the status "completed" or "needs_clarification".
"""


def agent_response(
    agent: str,
    task_id: str,
    record: dict,
    result,
    warnings: list,
    questions: list | None = None,
) -> dict:
    questions = questions or []

    return {
        "agent": agent,
        "task_id": task_id,
        "status": "needs_clarification" if questions else "completed",
        "dataset_id": record["id"],
        "filename": record["filename"],
        # A request that needs clarification returns no partial result.
        "result": None if questions else result,
        "warnings": warnings,
        "questions": questions,
    }
