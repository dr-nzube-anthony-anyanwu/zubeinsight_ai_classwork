import base64
import json
import math
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from app.config import MAX_COLUMNS, MAX_ROWS


def load_dataset(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()

    if suffix == ".csv":
        df = pd.read_csv(
            path,
            encoding="utf-8-sig",
            nrows=MAX_ROWS + 1,
        )

    elif suffix == ".xlsx":
        # XLSX files are ZIP archives.
        # Reject unusually large expanded workbooks in this mini app.
        try:
            with ZipFile(path) as workbook:
                expanded_size = sum(
                    item.file_size for item in workbook.infolist()
                )
                if expanded_size > 30 * 1024 * 1024:
                    raise ValueError(
                        "This Excel workbook is too large when expanded."
                    )
        except BadZipFile as exc:
            raise ValueError("This is not a valid XLSX file.") from exc

        # Only the first worksheet is used.
        df = pd.read_excel(
            path,
            sheet_name=0,
            engine="openpyxl",
            nrows=MAX_ROWS + 1,
        )

    else:
        raise ValueError("Upload a .csv or .xlsx file.")

    if df.empty:
        raise ValueError("The dataset has no data rows.")

    if len(df) > MAX_ROWS:
        raise ValueError(f"Use a dataset with at most {MAX_ROWS} rows.")

    if len(df.columns) > MAX_COLUMNS:
        raise ValueError(
            f"Use a dataset with at most {MAX_COLUMNS} columns."
        )

    # Give the rest of the application consistent column labels.
    df.columns = [str(column).strip() for column in df.columns]

    if any(not column for column in df.columns):
        raise ValueError("Every column must have a name.")

    if any(len(column) > 100 for column in df.columns):
        raise ValueError("Column names must be at most 100 characters.")

    if df.columns.duplicated().any():
        raise ValueError(
            "Column names must be unique after trimming spaces."
        )

    return df


def profile_dataset(df: pd.DataFrame) -> dict:
    # A whitespace-only cell counts as missing in the profile.
    # This does not change the original DataFrame.
    inspected = df.replace(r"^\s*$", np.nan, regex=True)

    missing = inspected.isna().sum()
    infinite_values = 0

    numeric = df.select_dtypes(include="number")

    if not numeric.empty:
        infinite_values = int(np.isinf(numeric).sum().sum())

    preview_df = inspected.head(5).copy()

    # Keep long cell values from making huge API responses.
    for column in preview_df.columns:
        preview_df[column] = preview_df[column].map(
            lambda value: value[:160]
            if isinstance(value, str)
            else value
        )

    preview = json.loads(
        preview_df.to_json(
            orient="records",
            date_format="iso",
        )
    )

    return {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "column_names": df.columns.tolist(),
        "data_types": df.dtypes.astype(str).to_dict(),
        "missing_values": {
            column: int(value)
            for column, value in missing.items()
        },
        "missing_percent": {
            column: round(float(value / len(df) * 100), 2)
            for column, value in missing.items()
        },
        "duplicate_rows": int(df.duplicated().sum()),
        "infinite_values": infinite_values,
        "preview": preview,
    }


def clean_dataset(df: pd.DataFrame, remove_duplicates: bool):
    cleaned = df.copy()
    actions = []

    text_columns = cleaned.select_dtypes(
        include=["object", "string"]
    ).columns

    blank_count = sum(
        int(
            cleaned[column]
            .map(
                lambda value: isinstance(value, str)
                and value.strip() == ""
            )
            .sum()
        )
        for column in text_columns
    )

    cleaned = cleaned.replace(r"^\s*$", np.nan, regex=True)

    if blank_count:
        actions.append(
            f"Converted {blank_count} whitespace-only cells to missing."
        )

    numeric_columns = cleaned.select_dtypes(
        include="number"
    ).columns

    if len(numeric_columns):
        infinite_count = int(
            np.isinf(cleaned[numeric_columns]).sum().sum()
        )

        cleaned[numeric_columns] = cleaned[
            numeric_columns
        ].replace([np.inf, -np.inf], np.nan)

        if infinite_count:
            actions.append(
                f"Converted {infinite_count} infinite values to missing."
            )

    if remove_duplicates:
        before = len(cleaned)
        cleaned = cleaned.drop_duplicates()
        removed = before - len(cleaned)

        actions.append(
            f"Removed {removed} fully identical duplicate rows."
        )
    else:
        actions.append("Duplicate rows were retained.")

    actions.append("Missing values were not filled automatically.")

    return cleaned, actions


def finite_number(value):
    if pd.isna(value):
        return None

    number = float(value)

    return number if math.isfinite(number) else None


def calculate_analytics(df: pd.DataFrame) -> dict:
    numeric = df.select_dtypes(include="number")

    statistics = {}

    # Limit the initial dashboard and report to ten numeric columns.
    for column in numeric.columns[:10]:
        series = numeric[column].dropna()

        statistics[column] = {
            "count": int(series.count()),
            "missing": int(df[column].isna().sum()),
            "mean": finite_number(series.mean()),
            "median": finite_number(series.median()),
            "min": finite_number(series.min()),
            "max": finite_number(series.max()),
        }

    result = {
        "rows_analyzed": int(len(df)),
        "numeric_columns_total": int(len(numeric.columns)),
        "numeric_statistics": statistics,
        "total_revenue": None,
        "revenue_values_count": 0,
        "revenue_by_service": [],
        "assumptions": [
            "Numeric summaries show at most the first ten numeric columns.",
            "Means and medians exclude missing values.",
            "Column data types are inferred; dates are not automatically parsed.",
        ],
    }

    if "revenue" in numeric.columns:
        result["total_revenue"] = finite_number(
            df["revenue"].sum(min_count=1)
        )
        result["revenue_values_count"] = int(
            df["revenue"].notna().sum()
        )

        result["assumptions"].append(
            "Revenue is summed across retained rows, regardless of status. "
            "The file must use one currency and record actual revenue per row."
        )

        if "service" in df.columns:
            grouped = (
                df.groupby("service", dropna=False)["revenue"]
                .sum(min_count=1)
                .dropna()
                .sort_values(ascending=False)
                .head(10)
            )

            result["revenue_by_service"] = [
                {
                    "service": (
                        "(Missing service)"
                        if pd.isna(service)
                        else str(service)[:100]
                    ),
                    "revenue": finite_number(value),
                }
                for service, value in grouped.items()
            ]

            result["assumptions"].append(
                "The service chart shows up to ten services by revenue."
            )

    return result


# Analytics Agent tools.
# Unlike calculate_analytics(), these take column names as inputs.
# They expect a value column that has already been checked as fully numeric.


def basic_metrics(df: pd.DataFrame, value_column: str) -> dict:
    values = df[value_column]

    return {
        "record_count": int(len(df)),
        "total": finite_number(values.sum()),
        "average_per_record": finite_number(values.mean()),
    }


def totals_by_category(
    df: pd.DataFrame,
    value_column: str,
    category_column: str,
) -> list:
    grouped = (
        df.groupby(category_column, dropna=False)[value_column]
        .agg(["sum", "count"])
        .sort_values("sum", ascending=False, kind="stable")
    )

    return [
        {
            "category": (
                "(Missing category)"
                if pd.isna(category)
                else str(category)[:100]
            ),
            "total": finite_number(row["sum"]),
            "records": int(row["count"]),
        }
        for category, row in grouped.iterrows()
    ]


def totals_by_month(
    df: pd.DataFrame,
    value_column: str,
    dates: pd.Series,
) -> list:
    frame = pd.DataFrame(
        {
            "period": dates.dt.to_period("M").astype(str),
            "date": dates,
            "value": df[value_column],
        }
    )

    grouped = frame.groupby("period").agg(
        total=("value", "sum"),
        records=("value", "count"),
        first_date=("date", "min"),
        last_date=("date", "max"),
    )

    return [
        {
            "period": period,
            "total": finite_number(row["total"]),
            "records": int(row["records"]),
            "first_date": row["first_date"].date().isoformat(),
            "last_date": row["last_date"].date().isoformat(),
        }
        for period, row in grouped.iterrows()
    ]


def compare_periods(previous: dict, current: dict) -> dict:
    change = current["total"] - previous["total"]

    # A percentage of a zero or negative baseline is not meaningful.
    percentage = (
        round(change / previous["total"] * 100, 2)
        if previous["total"] > 0
        else None
    )

    return {
        "previous_period": previous["period"],
        "current_period": current["period"],
        "absolute_change": finite_number(change),
        "percentage_change": percentage,
    }


def change_by_category(
    df: pd.DataFrame,
    value_column: str,
    category_column: str,
    dates: pd.Series,
    previous_period: str,
    current_period: str,
) -> list:
    """How much each category's total changed between two periods, and what
    share of the overall change that is. Arithmetic only: it says which
    category the change came from, never why it happened."""
    categories = df[category_column]
    frame = pd.DataFrame(
        {
            "period": dates.dt.to_period("M").astype(str),
            # Same labels as totals_by_category().
            "category": categories.astype(str).str[:100].where(
                categories.notna(),
                "(Missing category)",
            ),
            "value": df[value_column],
        }
    )
    frame = frame[frame["period"].isin([previous_period, current_period])]

    grouped = frame.groupby(["category", "period"])["value"].agg(
        ["sum", "count"]
    )
    overall_change = (
        frame.loc[frame["period"] == current_period, "value"].sum()
        - frame.loc[frame["period"] == previous_period, "value"].sum()
    )

    rows = []

    for category in frame["category"].drop_duplicates():
        def period_value(period, column):
            key = (category, period)
            return grouped.loc[key, column] if key in grouped.index else 0

        previous = period_value(previous_period, "sum")
        current = period_value(current_period, "sum")
        change = current - previous

        rows.append(
            {
                "category": category,
                "previous_total": finite_number(previous),
                "current_total": finite_number(current),
                # A category with no records in a period has a total of 0
                # for that period; the record counts make this visible.
                "previous_records": int(period_value(previous_period, "count")),
                "current_records": int(period_value(current_period, "count")),
                "change": finite_number(change),
                # A share of a zero overall change is not meaningful.
                "share_of_change_percent": (
                    round(change / overall_change * 100, 1)
                    if overall_change != 0
                    else None
                ),
            }
        )

    # Largest movement first, whichever direction it went.
    return sorted(rows, key=lambda row: abs(row["change"]), reverse=True)


def default_bin_edges(values: pd.Series) -> list:
    edges = np.histogram_bin_edges(values.to_numpy(dtype=float), bins="sturges")
    return [finite_number(edge) for edge in edges]


def histogram_counts(values: pd.Series, edges: list) -> list:
    # Each interval includes its lower edge and excludes its upper edge,
    # except the last interval, which includes both (numpy's rule).
    counts, _ = np.histogram(values.to_numpy(dtype=float), bins=edges)
    return [int(count) for count in counts]


def create_chart(analytics: dict):
    groups = [
        item
        for item in analytics["revenue_by_service"]
        if item["revenue"] is not None
    ]

    if not groups:
        return None

    labels = [item["service"] for item in groups]
    values = [item["revenue"] for item in groups]

    figure = Figure(figsize=(9, 5), layout="constrained")
    FigureCanvasAgg(figure)

    axis = figure.subplots()
    axis.barh(labels, values, color="#00A8A8")
    axis.invert_yaxis()
    axis.set_title("Revenue by service", color="#0A2540")
    axis.set_xlabel("Revenue — dataset currency")
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.grid(axis="x", alpha=0.2)
    axis.set_axisbelow(True)

    buffer = BytesIO()
    figure.savefig(buffer, format="png", dpi=130)
    figure.clear()

    return base64.b64encode(buffer.getvalue()).decode("ascii")