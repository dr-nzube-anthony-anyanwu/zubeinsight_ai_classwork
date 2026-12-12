"""Data Understanding Agent (Week 5).

Describes a stored dataset's structure and quality. It never changes the
data and never calculates business metrics.
"""
import pandas as pd

from app.analytics import profile_dataset
from app.handoff import agent_response


def profile_warnings(profile: dict) -> list:
    warnings = []

    for column, count in profile["missing_values"].items():
        if count:
            warnings.append(
                f"'{column}' has no value in {count} of {profile['rows']} "
                "rows (blank or whitespace-only)."
            )

    if profile["duplicate_rows"]:
        warnings.append(
            "Fully identical duplicate rows found: "
            f"{profile['duplicate_rows']}. A duplicate policy is needed "
            "before analysis."
        )

    if profile["infinite_values"]:
        warnings.append(
            f"Infinite numeric values found: {profile['infinite_values']}."
        )

    warnings.append(
        "Data types are inferred. Text columns, including any dates, "
        "are not parsed, and a column's name does not prove its meaning."
    )

    return warnings


def run_data_agent(task_id: str, record: dict, df: pd.DataFrame) -> dict:
    profile = profile_dataset(df)

    return agent_response(
        agent="data_agent",
        task_id=task_id,
        record=record,
        result=profile,
        warnings=profile_warnings(profile),
    )
