from app.analytics import (
    calculate_analytics,
    clean_dataset,
    create_chart,
    profile_dataset,
)
from app.insights import generate_insights


def run_workflow(df, remove_duplicates=False):
    steps = []

    original_profile = profile_dataset(df)
    steps.append("Profiled the original dataset.")

    cleaned, cleaning_actions = clean_dataset(
        df,
        remove_duplicates=remove_duplicates,
    )
    steps.append("Applied the selected cleaning policy.")

    analyzed_profile = profile_dataset(cleaned)

    analytics = calculate_analytics(cleaned)
    steps.append("Calculated numerical summaries and available clinic KPIs.")

    chart = create_chart(analytics)

    if chart:
        steps.append("Generated the revenue-by-service chart.")
    else:
        steps.append(
            "No revenue chart: suitable service/revenue data was unavailable."
        )

    insights = generate_insights(
        original_profile,
        analytics,
        cleaning_actions,
    )
    steps.append(
        f"Created an explanation using {insights['mode']} mode."
    )

    return {
        "original_profile": original_profile,
        "analyzed_profile": analyzed_profile,
        "cleaning_actions": cleaning_actions,
        "analytics": analytics,
        "chart_png_base64": chart,
        "insights": insights,
        "workflow_steps": steps,
    }