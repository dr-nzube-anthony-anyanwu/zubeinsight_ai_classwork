from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator


class AnalyzeRequest(BaseModel):
    dataset_id: UUID
    remove_duplicates: bool = False


class DataAgentRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=64)
    dataset_id: UUID


class AnalyticsAgentRequest(BaseModel):
    # An unknown field (for example "aggregation": "mean") is rejected,
    # never silently ignored while the agent calculates something else.
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1, max_length=64)
    dataset_id: UUID
    # Only operations listed here can run. Anything else is rejected (422).
    operation: Literal["overview"]
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    time_grain: Literal["month"] = "month"
    # Supplied by the person asking; never inferred from column names.
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    # None means "not decided yet".
    remove_duplicates: bool | None = None


class VisualizationAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1, max_length=64)
    dataset_id: UUID
    chart_type: Literal["bar", "line", "histogram"]
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    time_grain: Literal["month"] = "month"
    # Histogram only. Omit to let the agent choose (and report) the edges.
    bin_edges: list[FiniteFloat] | None = Field(
        default=None,
        min_length=2,
        max_length=51,
    )
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    remove_duplicates: bool | None = None

    @model_validator(mode="after")
    def check_fields_match_chart(self):
        # Each chart type takes only its own fields, so an extra field can
        # never silently change what the chart means.
        required = {
            "bar": "category_column",
            "line": "date_column",
            "histogram": None,
        }[self.chart_type]

        if required and getattr(self, required) is None:
            raise ValueError(
                f"A {self.chart_type} chart needs {required}. "
                f'Add a "{required}" line to the request.'
            )

        for name in ("category_column", "date_column", "bin_edges"):
            allowed = name == required or (
                name == "bin_edges" and self.chart_type == "histogram"
            )

            if not allowed and getattr(self, name) is not None:
                raise ValueError(
                    f"{name} does not apply to a {self.chart_type} chart. "
                    f'Delete the "{name}" line from the request.'
                )

        edges = self.bin_edges

        if edges and any(b <= a for a, b in zip(edges, edges[1:])):
            raise ValueError("bin_edges must be strictly increasing.")

        return self


class InsightAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1, max_length=64)
    dataset_id: UUID
    # The same fields the Analytics Agent needs: the Insight Agent explains
    # only the numbers that agent returns.
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    time_grain: Literal["month"] = "month"
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    remove_duplicates: bool | None = None
    # false = skip the model and return the checked facts only.
    use_ai: bool = True


class ReportAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1, max_length=64)
    dataset_id: UUID
    # The same fields as the Insight Agent: the report covers only the
    # numbers the Analytics Agent returns for this request.
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    time_grain: Literal["month"] = "month"
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    remove_duplicates: bool | None = None
    # false = the report's words are written by code, no model call.
    use_ai: bool = True


# Ready-made requests for the Examples list in /docs. Swagger's own
# example fills in every field, which no single chart type accepts.
DATASET_PLACEHOLDER = "paste-the-dataset_id-from-POST-/upload-here"

ANALYTICS_EXAMPLES = {
    "overview": {
        "summary": "Overview of clinic_payments_demo.csv",
        "value": {
            "task_id": "analytics_001",
            "dataset_id": DATASET_PLACEHOLDER,
            "operation": "overview",
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
            "remove_duplicates": None,
        },
    },
}

VISUALIZATION_EXAMPLES = {
    "bar": {
        "summary": "Bar chart: total by service",
        "value": {
            "task_id": "chart_bar_001",
            "dataset_id": DATASET_PLACEHOLDER,
            "chart_type": "bar",
            "value_column": "amount_paid",
            "category_column": "service",
            "currency": "NGN",
        },
    },
    "line": {
        "summary": "Line chart: total by month",
        "value": {
            "task_id": "chart_line_001",
            "dataset_id": DATASET_PLACEHOLDER,
            "chart_type": "line",
            "value_column": "amount_paid",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
        },
    },
    "histogram": {
        "summary": "Histogram: spread of individual payments",
        "value": {
            "task_id": "chart_hist_001",
            "dataset_id": DATASET_PLACEHOLDER,
            "chart_type": "histogram",
            "value_column": "amount_paid",
            "bin_edges": [0, 5000, 10000, 15000, 20000],
            "currency": "NGN",
        },
    },
    "histogram_auto": {
        "summary": "Histogram: let the agent choose the bins",
        "value": {
            "task_id": "chart_hist_002",
            "dataset_id": DATASET_PLACEHOLDER,
            "chart_type": "histogram",
            "value_column": "amount_paid",
            "currency": "NGN",
        },
    },
}

INSIGHT_EXAMPLES = {
    "ai": {
        "summary": "Explain the clinic payments (AI, checked)",
        "value": {
            "task_id": "insight_001",
            "dataset_id": DATASET_PLACEHOLDER,
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
            "use_ai": True,
        },
    },
    "local": {
        "summary": "Facts only, no AI",
        "value": {
            "task_id": "insight_002",
            "dataset_id": DATASET_PLACEHOLDER,
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
            "use_ai": False,
        },
    },
}

REPORT_EXAMPLES = {
    "ai": {
        "summary": "PDF report of the clinic payments (AI narrative, checked)",
        "value": {
            "task_id": "report_001",
            "dataset_id": DATASET_PLACEHOLDER,
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
            "use_ai": True,
        },
    },
    "local": {
        "summary": "PDF report, words written by code (no AI)",
        "value": {
            "task_id": "report_002",
            "dataset_id": DATASET_PLACEHOLDER,
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
            "use_ai": False,
        },
    },
}
