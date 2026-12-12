"""Week 10: wrap the existing agents with saved, owned records.

The agents still do the work exactly as in Weeks 6-9. This module only adds
the memory around them:

    check ownership -> create a "running" record -> run the agents
    -> store the files privately -> save the results -> mark "completed"

and tells the truth when one of those steps fails. Every call goes through a
MemoryStore that acts as the signed-in user, so Supabase's Row Level
Security applies as well as the checks written here.
"""
import copy
import hashlib
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException

from app.analytics import load_dataset
from app.analytics_agent import run_analytics_agent
from app import config
from app.config import STALE_RUN_MINUTES
from app.insight_agent import run_insight_agent
from app.memory_store import MemoryStore
from app.report_agent import run_report_agent
from app.schemas import (
    AnalyticsAgentRequest,
    InsightAgentRequest,
    ReportAgentRequest,
    VisualizationAgentRequest,
)
from app.storage import chart_path, report_path
from app.supabase_api import Conflict, SupabaseError
from app.uploads import CONTENT_TYPES
from app.visualization_agent import run_visualization_agent


logger = logging.getLogger(__name__)

DATASET_BUCKET = "datasets"
ARTIFACT_BUCKET = "artifacts"
# Chart images are shown on the page, so their links last an hour; a report
# link is made at the moment of download and lasts one minute.
CHART_LINK_SECONDS = 3600
REPORT_LINK_SECONDS = 60

# Which column each chart needs, and what to say when it was not chosen.
CHART_PLAN = {
    "bar": ("category_column", "Choose a category column to see totals by category."),
    "line": ("date_column", "Choose a date column to see totals by month."),
    "histogram": (None, None),
}

INTERRUPTED = (
    "Interrupted: this run did not finish (for example, the backend was "
    "stopped while it was working). Nothing from it was saved. Run it again."
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def short_task_id(prefix: str, record_id: str) -> str:
    return f"{prefix}_{record_id.replace('-', '')[:12]}"


# ---- storage paths: always start with the owner's user id ------------------

def dataset_object_path(user_id, project_id, dataset_id, suffix):
    return f"{user_id}/{project_id}/{dataset_id}{suffix}"


def chart_object_path(user_id, project_id, analysis_id, chart_id, file_format):
    return f"{user_id}/{project_id}/{analysis_id}/charts/{chart_id}.{file_format}"


def report_object_path(user_id, project_id, analysis_id, report_id):
    return f"{user_id}/{project_id}/{analysis_id}/reports/{report_id}.pdf"


def try_remove(store: MemoryStore, bucket: str, paths: list[str]):
    """Clean-up after a partial failure. If even that fails, log the exact
    paths so they can be removed by hand (the recovery task)."""
    if not paths:
        return
    try:
        store.remove(bucket, paths)
    except SupabaseError:
        logger.error("ORPHANED FILES (remove by hand from bucket %s): %s", bucket, paths)


def not_found(what: str) -> HTTPException:
    # The same answer for "does not exist" and "belongs to someone else":
    # never confirm that another user's id exists.
    return HTTPException(status_code=404, detail=f"{what} not found.")


# ---- projects ---------------------------------------------------------------

def require_project(store: MemoryStore, project_id: str) -> dict:
    project = store.get_project(project_id)
    if project is None:
        raise not_found("Project")
    return project


def project_detail(store: MemoryStore, project_id: str) -> dict:
    project = require_project(store, project_id)
    return {
        **project,
        "datasets": [public_dataset(row) for row in store.list_datasets(project_id)],
        "analyses": list_analyses(store, project_id),
    }


# ---- datasets ---------------------------------------------------------------

def public_dataset(row: dict) -> dict:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "project_name": row.get("project_name"),
        "filename": row["filename"],
        "size_bytes": row["size_bytes"],
        "sha256": row["sha256"],
        "source": row.get("source") or "web",
        "created_at": row["created_at"],
        "profile": row["profile"],
    }


def save_uploaded_dataset(store: MemoryStore, project_id: str, received: dict, source: str = "web") -> dict:
    """Store the checked upload privately, then record it in the project.
    source is "web" or "telegram" (Week 11): where the file came from."""
    local_path: Path = received["path"]
    try:
        require_project(store, project_id)
        object_path = dataset_object_path(
            store.user_id, project_id, received["dataset_id"], received["suffix"]
        )
        content = local_path.read_bytes()

        try:
            store.upload(DATASET_BUCKET, object_path, content, CONTENT_TYPES[received["suffix"]])
        except SupabaseError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"The file was checked but could not be stored ({exc.message}). Nothing was saved. Try again.",
            ) from exc

        # The profile's 5-row preview is left out: tables hold descriptions
        # of the data, not the data itself.
        profile = {key: value for key, value in received["profile"].items() if key != "preview"}

        try:
            row = store.create_dataset({
                "id": received["dataset_id"],
                "project_id": project_id,
                "filename": received["filename"],
                "size_bytes": received["size_bytes"],
                "sha256": received["sha256"],
                "storage_bucket": DATASET_BUCKET,
                "storage_path": object_path,
                "profile": profile,
                # "web" is the database default, so web uploads keep working
                # exactly as in Week 10.
                **({"source": source} if source != "web" else {}),
            })
        except SupabaseError as exc:
            try_remove(store, DATASET_BUCKET, [object_path])
            raise HTTPException(
                status_code=502,
                detail="The file was stored but its record could not be saved, so the file was removed. Try again.",
            ) from exc
    except Exception:
        local_path.unlink(missing_ok=True)
        raise

    # The local copy stays as a working cache for the agents.
    return public_dataset(row)


def require_dataset(store: MemoryStore, dataset_id: str) -> dict:
    dataset = store.get_dataset(dataset_id)
    if dataset is None:
        raise not_found("Dataset")
    return dataset


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_saved_dataframe(store: MemoryStore, dataset: dict):
    """The agents read a local file. If the local copy is missing or differs
    from the stored original (another computer, cleaned folder), download the
    stored file again and check its fingerprint."""
    suffix = Path(dataset["filename"]).suffix.lower()
    local = config.UPLOAD_DIR / f"{dataset['id']}{suffix}"

    if not local.exists() or sha256_of(local) != dataset["sha256"]:
        content = store.download(dataset["storage_bucket"], dataset["storage_path"])
        if hashlib.sha256(content).hexdigest() != dataset["sha256"]:
            raise ValueError("The stored file does not match its saved fingerprint.")
        temporary = local.with_suffix(".download")
        temporary.write_bytes(content)
        os.replace(temporary, local)

    record = {"id": dataset["id"], "filename": dataset["filename"], "profile": dataset["profile"]}
    return record, load_dataset(local)


# ---- interrupted runs -------------------------------------------------------

def is_stale(row: dict) -> bool:
    try:
        started = datetime.fromisoformat(row["created_at"])
    except (KeyError, TypeError, ValueError):
        return False
    return datetime.now(timezone.utc) - started > timedelta(minutes=STALE_RUN_MINUTES)


def reconcile_analysis(store: MemoryStore, row: dict) -> dict:
    """A run "running" for too long was interrupted: say so in the record."""
    if row.get("status") == "running" and is_stale(row):
        values = {"status": "failed", "error_message": INTERRUPTED, "completed_at": now()}
        try:
            if store.update_analysis(row["id"], values, only_if_status="running"):
                row = {**row, **values}
        except SupabaseError:
            logger.warning("Could not mark interrupted analysis %s as failed", row["id"])
    return row


def reconcile_report(store: MemoryStore, row: dict) -> dict:
    if row.get("status") == "generating" and is_stale(row):
        values = {"status": "failed", "error_message": INTERRUPTED, "completed_at": now()}
        try:
            if store.update_report(row["id"], values, only_if_status="generating"):
                row = {**row, **values}
        except SupabaseError:
            logger.warning("Could not mark interrupted report %s as failed", row["id"])
    return row


# ---- analyses ---------------------------------------------------------------

def analysis_config(body) -> dict:
    return {
        "value_column": body.value_column,
        "category_column": body.category_column,
        "date_column": body.date_column,
        "currency": body.currency,
        "remove_duplicates": body.remove_duplicates,
    }


def mark_analysis_failed(store: MemoryStore, analysis_id: str, message: str):
    try:
        store.update_analysis(
            analysis_id,
            {"status": "failed", "error_message": message, "completed_at": now()},
            only_if_status="running",
        )
    except SupabaseError:
        logger.error("Could not record the failure of analysis %s", analysis_id)


def draw_and_store_charts(store, analysis, dataset, config, record, df):
    """Run the Visualization Agent for each chart the settings allow and keep
    every file in private storage. One chart failing never hides the others."""
    charts, stored = {}, []

    for chart_type, (needed, reason) in CHART_PLAN.items():
        if needed and not config[needed]:
            charts[chart_type] = {"status": "skipped", "reason": reason}
            continue

        fields = {
            "value_column": config["value_column"],
            "currency": config["currency"],
            "remove_duplicates": config["remove_duplicates"],
        }
        if needed:
            fields[needed] = config[needed]

        try:
            envelope = run_visualization_agent(
                VisualizationAgentRequest(
                    task_id=short_task_id(f"app_{chart_type}", analysis["id"]),
                    dataset_id=dataset["id"],
                    chart_type=chart_type,
                    **fields,
                ),
                record,
                df,
                # PNG only: each interactive HTML chart is about 5 MB, too
                # much to store for every saved run. The exact values drawn
                # are saved in chart_data.
                formats=("png",),
            )
        except Exception:
            logger.exception("Visualization Agent failed (%s chart)", chart_type)
            charts[chart_type] = {
                "status": "failed",
                "message": "The Visualization Agent could not draw this chart. Inspect the backend terminal.",
            }
            continue

        if envelope["status"] != "completed":
            charts[chart_type] = {"status": "needs_clarification", "envelope": envelope}
            continue

        result = envelope["result"]
        this_chart = []
        try:
            for artifact in result["artifacts"]:
                file_format = artifact["format"]
                content = chart_path(result["chart_id"], file_format).read_bytes()
                object_path = chart_object_path(
                    store.user_id, analysis["project_id"], analysis["id"], result["chart_id"], file_format
                )
                store.upload(
                    ARTIFACT_BUCKET, object_path, content, artifact["media_type"].split(";")[0].strip()
                )
                this_chart.append(object_path)
                artifact["storage_path"] = object_path
        except (SupabaseError, OSError):
            logger.exception("Could not store the %s chart", chart_type)
            try_remove(store, ARTIFACT_BUCKET, this_chart)
            charts[chart_type] = {
                "status": "failed",
                "message": "The chart was drawn but could not be stored, so it was not saved.",
            }
            continue

        stored += this_chart
        envelope["warnings"].append(
            "Saved as a PNG image with its exact values. The interactive HTML "
            "version is not stored with saved analyses (it is about 5 MB per chart)."
        )
        charts[chart_type] = {"status": "completed", "envelope": envelope}

    return charts, stored


def run_saved_analysis(store: MemoryStore, body, source: str = "web") -> dict:
    project_id, dataset_id, request_id = str(body.project_id), str(body.dataset_id), str(body.request_id)

    # 1-2. Ownership: the project and the dataset must both be yours, and
    # the dataset must be in that project.
    require_project(store, project_id)
    dataset = store.get_dataset(dataset_id)
    if dataset is None or dataset["project_id"] != project_id:
        raise not_found("Dataset in this project")

    # A repeated click (same request_id) returns the first record.
    earlier = store.find_analysis(project_id, request_id)
    if earlier:
        return {**analysis_detail(store, earlier["id"]), "reused": True}

    config = analysis_config(body)

    # 3. The "running" record is saved BEFORE any work starts.
    try:
        analysis = store.create_analysis({
            "project_id": project_id,
            "dataset_id": dataset_id,
            "request_id": request_id,
            "status": "running",
            "request_config": config,
            **({"source": source} if source != "web" else {}),
        })
    except Conflict:
        earlier = store.find_analysis(project_id, request_id)
        if earlier is None:
            raise
        return {**analysis_detail(store, earlier["id"]), "reused": True}

    analysis_id = analysis["id"]

    try:
        record, df = load_saved_dataframe(store, dataset)
    except Exception:
        logger.exception("Could not load dataset %s", dataset_id)
        mark_analysis_failed(store, analysis_id, "The stored dataset could not be read. Upload it again.")
        return analysis_detail(store, analysis_id)

    # 4. The existing agents do the work, unchanged.
    try:
        analytics = run_analytics_agent(
            AnalyticsAgentRequest(
                task_id=short_task_id("app_analytics", analysis_id),
                dataset_id=dataset_id,
                operation="overview",
                **config,
            ),
            record,
            df,
        )
    except Exception:
        logger.exception("Analytics Agent failed")
        mark_analysis_failed(store, analysis_id, "The Analytics Agent failed. Inspect the backend terminal for the error.")
        return analysis_detail(store, analysis_id)

    stored = []
    if analytics["status"] == "completed":
        charts, stored = draw_and_store_charts(store, analysis, dataset, config, record, df)
        status = "completed"
    else:
        # The agent asked a question (for example about duplicate rows):
        # no numbers were calculated, and the record says exactly that.
        charts, status = {}, "needs_clarification"

    # 5-6. Save the actual results; only then is the run "completed".
    try:
        saved = store.update_analysis(
            analysis_id,
            {
                "status": status,
                "result_json": {"analytics": analytics, "charts": charts},
                "completed_at": now(),
            },
            only_if_status="running",
        )
    except SupabaseError as exc:
        try_remove(store, ARTIFACT_BUCKET, stored)
        mark_analysis_failed(store, analysis_id, "The analysis ran, but its results could not be saved.")
        raise HTTPException(
            status_code=502,
            detail=(
                "The analysis ran, but its results could not be saved to the database, "
                "so it is NOT stored as completed. Try again."
            ),
        ) from exc

    if saved is None:
        try_remove(store, ARTIFACT_BUCKET, stored)
        raise HTTPException(
            status_code=409,
            detail="This run was already closed (marked as interrupted) before it finished. Run it again.",
        )

    # 7. Return what was SAVED (read back), not what is still in memory.
    return analysis_detail(store, analysis_id)


def with_chart_links(store: MemoryStore, result: dict | None) -> dict | None:
    """Add a fresh, short-lived link to each stored chart file. The links are
    made for this response only and are never saved."""
    if not result:
        return result
    result = copy.deepcopy(result)   # never change the saved record itself
    for outcome in (result.get("charts") or {}).values():
        envelope = outcome.get("envelope") if isinstance(outcome, dict) else None
        chart = (envelope or {}).get("result") or {}
        for artifact in chart.get("artifacts", []):
            path = artifact.get("storage_path")
            if not path:
                continue
            try:
                artifact["signed_url"] = store.signed_url(ARTIFACT_BUCKET, path, CHART_LINK_SECONDS)
            except SupabaseError:
                artifact["signed_url"] = None
                artifact["missing"] = True
    return result


def public_report(row: dict) -> dict:
    options = row.get("options") or {}
    return {
        "id": row["id"],
        "analysis_id": row["analysis_id"],
        "project_id": row.get("project_id"),
        "project_name": row.get("project_name"),
        "dataset_filename": row.get("dataset_filename"),
        "status": row["status"],
        "source": row.get("source") or "web",
        "title": row.get("title"),
        "filename": row.get("filename"),
        "size_bytes": row.get("size_bytes"),
        "mode": options.get("mode"),
        "model": options.get("model"),
        "notice": options.get("notice"),
        "fallback_reason": options.get("fallback_reason"),
        "use_ai": options.get("use_ai"),
        "error_message": row.get("error_message"),
        "created_at": row["created_at"],
        "completed_at": row.get("completed_at"),
    }


def analysis_detail(store: MemoryStore, analysis_id: str) -> dict:
    row = store.get_analysis(analysis_id)
    if row is None:
        raise not_found("Analysis")
    row = reconcile_analysis(store, row)
    reports = [public_report(reconcile_report(store, item)) for item in store.list_reports(analysis_id)]

    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "project_name": row.get("project_name"),
        "dataset_id": row["dataset_id"],
        "dataset_filename": row.get("dataset_filename"),
        "dataset_profile": row.get("dataset_profile"),
        "status": row["status"],
        "source": row.get("source") or "web",
        "request_config": row["request_config"],
        "result": with_chart_links(store, row.get("result_json")),
        "insight": row.get("insight_json"),
        "error_message": row.get("error_message"),
        "created_at": row["created_at"],
        "completed_at": row.get("completed_at"),
        "reports": reports,
        "reused": False,
    }


def list_analyses(store: MemoryStore, project_id: str | None = None) -> list[dict]:
    items = []
    for row in store.list_analyses(project_id):
        row = reconcile_analysis(store, row)
        reports = row.get("reports") or []
        items.append({
            "id": row["id"],
            "project_id": row["project_id"],
            "project_name": row.get("project_name"),
            "dataset_id": row["dataset_id"],
            "dataset_filename": row.get("dataset_filename"),
            "status": row["status"],
            "source": row.get("source") or "web",
            "error_message": row.get("error_message"),
            "created_at": row["created_at"],
            "completed_at": row.get("completed_at"),
            "ready_reports": sum(1 for item in reports if item.get("status") == "ready"),
        })
    return items


def require_completed_analysis(store: MemoryStore, analysis_id: str) -> dict:
    row = store.get_analysis(analysis_id)
    if row is None:
        raise not_found("Analysis")
    if row["status"] != "completed":
        raise HTTPException(
            status_code=409,
            detail=f"Only a completed analysis can be used for this (this one is {row['status']}).",
        )
    return row


def run_saved_insight(store: MemoryStore, analysis_id: str, use_ai: bool) -> dict:
    row = require_completed_analysis(store, analysis_id)
    dataset = require_dataset(store, row["dataset_id"])

    try:
        record, df = load_saved_dataframe(store, dataset)
        envelope = run_insight_agent(
            InsightAgentRequest(
                task_id=short_task_id("app_insight", analysis_id),
                dataset_id=row["dataset_id"],
                use_ai=use_ai,
                **row["request_config"],
            ),
            record,
            df,
        )
    except Exception as exc:
        logger.exception("Insight Agent failed")
        raise HTTPException(
            status_code=500,
            detail="The Insight Agent failed. Inspect the backend terminal for the error.",
        ) from exc

    try:
        saved = store.update_analysis(analysis_id, {"insight_json": envelope})
    except SupabaseError as exc:
        raise HTTPException(
            status_code=502,
            detail="The explanation was written but could not be saved. Try again.",
        ) from exc
    if saved is None:
        raise not_found("Analysis")
    return envelope


# ---- reports ----------------------------------------------------------------

def mark_report_failed(store: MemoryStore, report_id: str, message: str):
    try:
        store.update_report(
            report_id,
            {"status": "failed", "error_message": message, "completed_at": now()},
            only_if_status="generating",
        )
    except SupabaseError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"{message} The failure could not be recorded either.",
        ) from exc


def report_detail(store: MemoryStore, report_id: str) -> dict:
    row = store.get_report(report_id)
    if row is None:
        raise not_found("Report")
    return public_report(reconcile_report(store, row))


def create_saved_report(
    store: MemoryStore, analysis_id: str, use_ai: bool, request_id: str, source: str = "web"
) -> dict:
    analysis = require_completed_analysis(store, analysis_id)

    earlier = store.find_report(analysis_id, request_id)
    if earlier:
        return {**report_detail(store, earlier["id"]), "reused": True}

    try:
        report = store.create_report({
            "analysis_id": analysis_id,
            "request_id": request_id,
            "status": "generating",
            "options": {"use_ai": use_ai},
            **({"source": source} if source != "web" else {}),
        })
    except Conflict:
        earlier = store.find_report(analysis_id, request_id)
        if earlier is None:
            raise
        return {**report_detail(store, earlier["id"]), "reused": True}

    report_id = report["id"]

    def failed(message: str) -> dict:
        mark_report_failed(store, report_id, message)
        return report_detail(store, report_id)

    try:
        dataset = require_dataset(store, analysis["dataset_id"])
        record, df = load_saved_dataframe(store, dataset)
        envelope = run_report_agent(
            ReportAgentRequest(
                task_id=short_task_id("app_report", report_id),
                dataset_id=analysis["dataset_id"],
                use_ai=use_ai,
                **analysis["request_config"],
            ),
            record,
            df,
        )
    except Exception:
        logger.exception("Report Agent failed")
        return failed("The Report Agent failed. Inspect the backend terminal for the error.")

    if envelope["status"] != "completed" or not envelope["result"]:
        return failed("The Report Agent needs a decision first: " + " ".join(envelope["questions"])[:400])

    result = envelope["result"]
    try:
        pdf = report_path(result["report_id"]).read_bytes()
    except OSError:
        return failed("The PDF was not found after it was generated. Try again.")

    object_path = report_object_path(store.user_id, analysis["project_id"], analysis_id, report_id)
    try:
        store.upload(ARTIFACT_BUCKET, object_path, pdf, "application/pdf")
    except SupabaseError:
        return failed("The PDF was generated but could not be stored, so the report is not ready. Try again.")

    # "Ready" only after BOTH the file and its record are saved.
    try:
        saved = store.update_report(
            report_id,
            {
                "status": "ready",
                "title": result["title"],
                "storage_path": object_path,
                "filename": f"zanyra-report-{report_id}.pdf",
                "size_bytes": len(pdf),
                "options": {
                    "use_ai": use_ai,
                    "mode": result["mode"],
                    "model": result["model"],
                    "notice": result["notice"],
                    "fallback_reason": result["fallback_reason"],
                    "warnings": envelope["warnings"],
                },
                "completed_at": now(),
            },
            only_if_status="generating",
        )
    except SupabaseError:
        try_remove(store, ARTIFACT_BUCKET, [object_path])
        return failed("The PDF was stored but its record could not be saved, so the file was removed. Try again.")

    if saved is None:
        try_remove(store, ARTIFACT_BUCKET, [object_path])
        raise HTTPException(
            status_code=409,
            detail="This report was already closed (marked as interrupted) before it finished. Generate it again.",
        )

    return {**report_detail(store, report_id), "reused": False}


def list_reports(store: MemoryStore) -> list[dict]:
    return [public_report(reconcile_report(store, row)) for row in store.list_reports()]


def report_download_link(store: MemoryStore, report_id: str) -> dict:
    """Checks ownership (RLS + here), then makes a NEW one-minute link."""
    report = store.get_report(report_id)
    if report is None:
        raise not_found("Report")
    report = reconcile_report(store, report)
    if report["status"] != "ready":
        raise HTTPException(
            status_code=409,
            detail=f"This report is not ready to download (status: {report['status']}).",
        )

    try:
        url = store.signed_url(
            report["storage_bucket"], report["storage_path"], REPORT_LINK_SECONDS, report["filename"]
        )
    except SupabaseError as exc:
        if exc.status == 404:
            raise HTTPException(
                status_code=410,
                detail="The stored PDF is missing. Generate the report again.",
            ) from exc
        raise

    return {"url": url, "expires_in": REPORT_LINK_SECONDS, "filename": report["filename"]}
