"""Analytics Agent (Week 6): a constrained workflow.

It validates a structured request, then runs fixed deterministic tools from
analytics.py. No model chooses the tools or writes the numbers. If the data
cannot support the request, it asks instead of guessing.
"""
import numpy as np
import pandas as pd

from app.analytics import (
    basic_metrics,
    change_by_category,
    clean_dataset,
    compare_periods,
    totals_by_category,
    totals_by_month,
)
from app.handoff import agent_response
from app.schemas import AnalyticsAgentRequest


MAX_CATEGORIES = 50


def example(values: pd.Series) -> str:
    return repr(str(values.iloc[0])[:40])


def check_columns(request: AnalyticsAgentRequest, profile: dict) -> list:
    available = profile["column_names"]
    requested = [
        request.value_column,
        request.category_column,
        request.date_column,
    ]

    missing = [
        name
        for name in requested
        if name is not None and name not in available
    ]

    if not missing:
        return []

    return [
        f"Column '{name}' is not in this dataset. "
        f"Available columns: {', '.join(available)}."
        for name in missing
    ]


def numeric_values(values: pd.Series, column: str):
    numbers = pd.to_numeric(values, errors="coerce")
    questions = []

    # clean_dataset() has already turned blanks and infinite numbers into NaN.
    blank = values.isna()

    if blank.any():
        questions.append(
            f"Rows with no usable value in '{column}' (blank or infinite): "
            f"{int(blank.sum())}. Should these rows be excluded, or should "
            "the file be corrected first? Unknown amounts are never treated "
            "as 0."
        )

    invalid = values.notna() & ~np.isfinite(numbers.astype(float))

    if invalid.any():
        questions.append(
            f"Values in '{column}' that are not plain numbers: "
            f"{int(invalid.sum())}, for example {example(values[invalid])}. "
            "Please correct them (no commas or currency symbols)."
        )

    return numbers, questions


def parsed_dates(values: pd.Series, column: str):
    if pd.api.types.is_datetime64_any_dtype(values):
        dates = values
    else:
        dates = pd.to_datetime(
            values.astype("string"),
            format="%Y-%m-%d",
            errors="coerce",
        )

    questions = []

    if values.isna().any():
        questions.append(
            f"Rows with no date in '{column}': {int(values.isna().sum())}. "
            "Should they be excluded, or should the file be corrected first?"
        )

    invalid = values.notna() & dates.isna()

    if invalid.any():
        questions.append(
            f"Values in '{column}' that are not dates in YYYY-MM-DD format: "
            f"{int(invalid.sum())}, for example {example(values[invalid])}. "
            "Formats such as 01/09/2026 are ambiguous, so they are not guessed."
        )

    return dates, questions


def period_warnings(periods: list) -> list:
    coverage = ", ".join(
        f"{item['period']} from {item['first_date']} to {item['last_date']}"
        for item in periods
    )

    warnings = [
        f"Period totals cover only the supplied records: {coverage}. "
        "They are not complete monthly totals unless the file is known to "
        "cover every day."
    ]

    if len(periods) < 2:
        warnings.append(
            "Only one period is present, so no period comparison was made."
        )
    else:
        warnings.append(
            "A change between two periods is not a trend and does not show "
            "a cause."
        )

        previous, current = periods[-2], periods[-1]
        gap = pd.Period(current["period"]) - pd.Period(previous["period"])

        if gap.n != 1:
            warnings.append(
                f"The compared periods {previous['period']} and "
                f"{current['period']} are not consecutive months."
            )

        if previous["total"] <= 0:
            warnings.append(
                "The previous period's total is zero or negative, so no "
                "percentage change was calculated."
            )

    return warnings


def prepare_data(
    request: AnalyticsAgentRequest,
    record: dict,
    df: pd.DataFrame,
):
    """Return (prepared copy, parsed dates or None, preparation actions,
    questions). If there are questions, nothing else may be used."""

    # 1. Use the stored Data Understanding profile to check the request.
    profile = record["profile"]
    questions = check_columns(request, profile)

    if questions:
        return None, None, [], questions

    if profile["duplicate_rows"] and request.remove_duplicates is None:
        return None, None, [], [
            "Fully identical duplicate rows found: "
            f"{profile['duplicate_rows']}. Set remove_duplicates to true "
            "to remove them or false to keep them."
        ]

    # 2. Apply the agreed preparation policy to a copy. The upload is unchanged.
    prepared, actions = clean_dataset(
        df,
        remove_duplicates=bool(request.remove_duplicates),
    )

    # 3. Check that the values can support the calculation.
    numbers, questions = numeric_values(
        prepared[request.value_column],
        request.value_column,
    )

    dates = None

    if request.date_column:
        dates, date_questions = parsed_dates(
            prepared[request.date_column],
            request.date_column,
        )
        questions += date_questions

    if questions:
        return None, None, [], questions

    prepared[request.value_column] = numbers

    return prepared, dates, actions, []


def run_analytics_agent(
    request: AnalyticsAgentRequest,
    record: dict,
    df: pd.DataFrame,
) -> dict:
    def respond(result, warnings, questions, definitions=None):
        response = agent_response(
            agent="analytics_agent",
            task_id=request.task_id,
            record=record,
            result=result,
            warnings=warnings,
            questions=questions,
        )
        response["definitions"] = definitions
        return response

    # Steps 1-3: check the request and prepare a validated copy.
    prepared, dates, actions, questions = prepare_data(request, record, df)

    if questions:
        return respond(None, [], questions)

    # 4. Run the deterministic tools.
    warnings = []
    result = {
        "metrics": basic_metrics(prepared, request.value_column),
        "category_totals": None,
        "period_totals": None,
        "period_comparison": None,
        "category_changes": None,
    }

    if request.category_column:
        categories = totals_by_category(
            prepared,
            request.value_column,
            request.category_column,
        )

        if len(categories) > MAX_CATEGORIES:
            warnings.append(
                f"Showing the {MAX_CATEGORIES} highest of "
                f"{len(categories)} categories."
            )

        if prepared[request.category_column].isna().any():
            warnings.append(
                f"Some rows have no value in '{request.category_column}'. "
                "They are grouped as '(Missing category)'."
            )

        result["category_totals"] = categories[:MAX_CATEGORIES]

    if dates is not None:
        periods = totals_by_month(prepared, request.value_column, dates)
        result["period_totals"] = periods

        if len(periods) >= 2:
            result["period_comparison"] = compare_periods(
                periods[-2],
                periods[-1],
            )

            # Which categories the change between the two periods came from.
            if request.category_column:
                changes = change_by_category(
                    prepared,
                    request.value_column,
                    request.category_column,
                    dates,
                    periods[-2]["period"],
                    periods[-1]["period"],
                )
                result["category_changes"] = changes[:MAX_CATEGORIES]

        warnings += period_warnings(periods)

    if request.currency is None:
        warnings.insert(
            0,
            "No currency was supplied. Amounts are in the dataset's own "
            "units; the currency was not inferred from column names.",
        )

    # 5. Say exactly how the numbers were produced.
    definitions = {
        "operation": request.operation,
        "value_column": request.value_column,
        "currency": request.currency,
        "category_column": request.category_column,
        "date_column": request.date_column,
        "date_format": "YYYY-MM-DD" if request.date_column else None,
        "time_grain": request.time_grain if request.date_column else None,
        "rows_in_file": int(len(df)),
        "rows_included": int(len(prepared)),
        "filters": [],
        "average": (
            "total divided by included records "
            "(per record, not per person)"
        ),
        "preparation_actions": actions,
    }

    return respond(result, warnings, [], definitions)
