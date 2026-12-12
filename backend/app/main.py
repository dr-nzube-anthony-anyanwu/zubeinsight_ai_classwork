import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Body, Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app.analytics import load_dataset
from app.analytics_agent import run_analytics_agent
from app.config import (
    UPLOAD_DIR,
    settings,
)
from app.data_agent import run_data_agent
from app.insight_agent import run_insight_agent
from app.automation_routes import router as automation_router
from app.memory_routes import router as memory_router
from app import telegram_store
from app.telegram_routes import bridge as telegram_bridge, dashboard as telegram_dashboard
from app.supabase_api import SupabaseError
from app.report_agent import run_report_agent
from app.reports import build_report
from app.schemas import (
    ANALYTICS_EXAMPLES,
    INSIGHT_EXAMPLES,
    REPORT_EXAMPLES,
    VISUALIZATION_EXAMPLES,
    AnalyticsAgentRequest,
    AnalyzeRequest,
    DataAgentRequest,
    InsightAgentRequest,
    ReportAgentRequest,
    VisualizationAgentRequest,
)
from app.storage import (
    chart_path,
    get_dataset,
    initialize_storage,
    list_datasets,
    report_path,
    save_dataset,
    save_result,
)
from app.uploads import receive_dataset_file
from app.visualization_agent import MEDIA_TYPES, run_visualization_agent
from app.workflow import run_workflow


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_storage()
    telegram_store.initialize()
    yield


app = FastAPI(
    title="ZANYRA Mini API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    # Week 13: a list, so the Vercel dashboard AND localhost can both call it.
    allow_origins=settings.frontend_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    # Authorization carries the signed-in user's Supabase token (Week 10).
    allow_headers=["Content-Type", "Authorization"],
)

# Week 10: signed-in routes for projects, saved analyses and stored reports.
app.include_router(memory_router)
# Week 11: the Telegram Analytics Assistant (OpenClaw plugin + dashboard page).
app.include_router(telegram_dashboard)
app.include_router(telegram_bridge)
# Week 12: autonomous analytics (schedules, Run now, run history). The
# scheduler itself is a SEPARATE program (app/scheduler.py), never started here.
app.include_router(automation_router)


@app.exception_handler(SupabaseError)
async def supabase_error(request: Request, exc: SupabaseError):
    # Short, safe sentences only (see supabase_api._error); never raw details.
    return JSONResponse(status_code=exc.status, content={"detail": exc.message})


def demo_routes_open() -> None:
    # Week 13: production setting. See open_demo_routes in app/config.py.
    if not settings.open_demo_routes:
        raise HTTPException(
            status_code=404,
            detail="This route is switched off on this server. Sign in to the dashboard instead.",
        )


# Added to every Weeks 6-9 route below (the ones without a sign-in).
DEMO_ROUTES = [Depends(demo_routes_open)]


def require_dataset(dataset_id: str):
    record = get_dataset(dataset_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Dataset not found.",
        )

    return record


def stored_path(record: dict):
    suffix = Path(record["filename"]).suffix.lower()
    return UPLOAD_DIR / f"{record['id']}{suffix}"


@app.get("/health")
def health():
    return {
        "status": "ok",
        "application": "ZANYRA Mini",
    }


@app.post("/upload", dependencies=DEMO_ROUTES)
async def upload_dataset(file: UploadFile):
    # The Weeks 6-9 route: no sign-in, saved in the local SQLite registry.
    # Signed-in users upload into a project with POST /app/projects/{id}/datasets.
    try:
        received = await receive_dataset_file(file, UPLOAD_DIR)
    finally:
        await file.close()

    try:
        await run_in_threadpool(
            save_dataset,
            received["dataset_id"],
            received["filename"],
            received["profile"],
        )
    except Exception:
        received["path"].unlink(missing_ok=True)
        raise

    return {
        "dataset_id": received["dataset_id"],
        "filename": received["filename"],
        "profile": received["profile"],
    }


@app.post("/analyze", dependencies=DEMO_ROUTES)
def analyze_dataset(request: AnalyzeRequest):
    dataset_id = str(request.dataset_id)
    record = require_dataset(dataset_id)
    path = stored_path(record)

    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="The stored data file is missing.",
        )

    try:
        df = load_dataset(path)

        result = run_workflow(
            df,
            remove_duplicates=request.remove_duplicates,
        )

        save_result(dataset_id, result)

        return {
            "dataset_id": dataset_id,
            "filename": record["filename"],
            **result,
        }

    except Exception as exc:
        logger.exception("Analysis failed")

        raise HTTPException(
            status_code=500,
            detail=(
                "Analysis failed. Inspect the backend terminal "
                "for the error."
            ),
        ) from exc


def load_stored_dataset(dataset_id: str, agent_name: str):
    record = require_dataset(dataset_id)
    path = stored_path(record)

    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="The stored data file is missing.",
        )

    try:
        return record, load_dataset(path)
    except Exception as exc:
        logger.exception("%s could not read the dataset", agent_name)

        raise HTTPException(
            status_code=500,
            detail=(
                f"{agent_name} failed. Inspect the backend terminal "
                "for the error."
            ),
        ) from exc


@app.post("/agents/data", dependencies=DEMO_ROUTES)
def data_agent(request: DataAgentRequest):
    record, df = load_stored_dataset(
        str(request.dataset_id),
        "The Data Understanding Agent",
    )

    return run_data_agent(request.task_id, record, df)


@app.post("/agents/analytics", dependencies=DEMO_ROUTES)
def analytics_agent(
    request: Annotated[
        AnalyticsAgentRequest,
        Body(openapi_examples=ANALYTICS_EXAMPLES),
    ],
):
    record, df = load_stored_dataset(
        str(request.dataset_id),
        "The Analytics Agent",
    )

    # Returns the result only. It is not saved, so the /analyze result
    # used by the PDF report is never overwritten.
    try:
        return run_analytics_agent(request, record, df)
    except Exception as exc:
        logger.exception("Analytics Agent failed")

        raise HTTPException(
            status_code=500,
            detail=(
                "The Analytics Agent failed. Inspect the backend terminal "
                "for the error."
            ),
        ) from exc


@app.post("/agents/visualization", dependencies=DEMO_ROUTES)
def visualization_agent(
    request: Annotated[
        VisualizationAgentRequest,
        Body(openapi_examples=VISUALIZATION_EXAMPLES),
    ],
):
    record, df = load_stored_dataset(
        str(request.dataset_id),
        "The Visualization Agent",
    )

    try:
        return run_visualization_agent(request, record, df)
    except Exception as exc:
        logger.exception("Visualization Agent failed")

        raise HTTPException(
            status_code=500,
            detail=(
                "The Visualization Agent failed. Inspect the backend "
                "terminal for the error."
            ),
        ) from exc


@app.post("/agents/insight", dependencies=DEMO_ROUTES)
def insight_agent(
    request: Annotated[
        InsightAgentRequest,
        Body(openapi_examples=INSIGHT_EXAMPLES),
    ],
):
    record, df = load_stored_dataset(
        str(request.dataset_id),
        "The Insight Agent",
    )

    # Like the other agents, the result is returned, not saved.
    try:
        return run_insight_agent(request, record, df)
    except Exception as exc:
        logger.exception("Insight Agent failed")

        raise HTTPException(
            status_code=500,
            detail=(
                "The Insight Agent failed. Inspect the backend terminal "
                "for the error."
            ),
        ) from exc


@app.post("/agents/report", dependencies=DEMO_ROUTES)
def report_agent(
    request: Annotated[
        ReportAgentRequest,
        Body(openapi_examples=REPORT_EXAMPLES),
    ],
):
    record, df = load_stored_dataset(
        str(request.dataset_id),
        "The Report Agent",
    )

    # The PDF is saved under a new report_id and downloaded from the
    # artifact's download_url. The dataset's /analyze result is unchanged.
    try:
        return run_report_agent(request, record, df)
    except Exception as exc:
        logger.exception("Report Agent failed")

        raise HTTPException(
            status_code=500,
            detail=(
                "The Report Agent failed. Inspect the backend terminal "
                "for the error."
            ),
        ) from exc


@app.get("/agents/report/{report_id}/pdf", dependencies=DEMO_ROUTES)
def download_agent_report(report_id: UUID):
    # report_id is validated as a UUID, so the path stays in the report folder.
    path = report_path(report_id)

    if not path.exists():
        raise HTTPException(status_code=404, detail="Report not found.")

    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"zanyra-report-{report_id}.pdf",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/charts/{chart_id}/{file_format}", dependencies=DEMO_ROUTES)
def download_chart(chart_id: UUID, file_format: Literal["html", "png"]):
    # Both parts are validated (a UUID and one of two formats), so a
    # request can never reach a file outside the chart folder.
    path = chart_path(chart_id, file_format)

    if not path.exists():
        raise HTTPException(status_code=404, detail="Chart not found.")

    return FileResponse(
        path,
        media_type=MEDIA_TYPES[file_format],
        filename=f"zanyra-chart-{chart_id}.{file_format}",
        # The HTML is downloaded and opened from disk, not run on this
        # server's address. The PNG can be shown in the browser.
        content_disposition_type=(
            "attachment" if file_format == "html" else "inline"
        ),
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/history", dependencies=DEMO_ROUTES)
def history():
    return list_datasets()


@app.get("/datasets/{dataset_id}", dependencies=DEMO_ROUTES)
def dataset_details(dataset_id: UUID):
    return require_dataset(str(dataset_id))


@app.get("/reports/{dataset_id}", dependencies=DEMO_ROUTES)
def download_report(dataset_id: UUID):
    record = require_dataset(str(dataset_id))

    if record["result"] is None:
        raise HTTPException(
            status_code=400,
            detail="Analyse this dataset before downloading a report.",
        )

    pdf_bytes = build_report(record)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="zanyra-report-{dataset_id}.pdf"'
            )
        },
    )