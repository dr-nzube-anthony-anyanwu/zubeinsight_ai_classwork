"""Week 10 routes. Every route here needs a signed-in user.

The browser sends   Authorization: Bearer <Supabase access token>.
The backend asks Supabase who that is (current_store), and from then on acts
AS that user. The owner of anything new comes from that verified identity,
never from the request body.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import application_memory as memory
from app import config
from app.memory_store import MemoryStore
from app.supabase_api import UserDatabase, verify_token
from app.uploads import receive_dataset_file


router = APIRouter(prefix="/app", tags=["Week 10: signed-in application memory"])


def current_store(
    authorization: Annotated[str | None, Header()] = None,
) -> MemoryStore:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Sign in first. This route needs an 'Authorization: Bearer <token>' header.",
        )
    user = verify_token(token.strip())
    return MemoryStore(UserDatabase(user))


Store = Annotated[MemoryStore, Depends(current_store)]


# ---- request bodies (unknown fields are rejected) ---------------------------

class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)

    @field_validator("name", "description")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()

    @field_validator("name")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Give the project a name.")
        return value


class SavedAnalysisRequest(BaseModel):
    # Note: no owner_id. Ownership comes from the token, never from here.
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    dataset_id: UUID
    # Made fresh by the browser for each click. Sending the same one again
    # returns the first result instead of a duplicate run.
    request_id: UUID
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    remove_duplicates: bool | None = None


class InsightBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    use_ai: bool = True


class ReportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    use_ai: bool = True


# ---- who am I ---------------------------------------------------------------

@router.get("/me")
def me(store: Store):
    profile = store.profile() or {}
    return {
        "id": store.user_id,
        "email": store.db.user.email,
        "display_name": profile.get("display_name") or "",
    }


# ---- projects ---------------------------------------------------------------

@router.get("/projects")
def list_projects(store: Store):
    return store.list_projects()


@router.post("/projects", status_code=201)
def create_project(body: ProjectCreate, store: Store):
    return store.create_project(body.name, body.description)


@router.get("/projects/{project_id}")
def get_project(project_id: UUID, store: Store):
    return memory.project_detail(store, str(project_id))


# ---- datasets ---------------------------------------------------------------

@router.post("/projects/{project_id}/datasets", status_code=201)
async def upload_project_dataset(project_id: UUID, file: UploadFile, store: Store):
    # Check the project BEFORE reading a possibly large file.
    await run_in_threadpool(memory.require_project, store, str(project_id))
    try:
        received = await receive_dataset_file(file, config.UPLOAD_DIR)
    finally:
        await file.close()
    return await run_in_threadpool(memory.save_uploaded_dataset, store, str(project_id), received)


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: UUID, store: Store):
    return memory.public_dataset(memory.require_dataset(store, str(dataset_id)))


# ---- analyses ---------------------------------------------------------------

@router.post("/analyses")
def run_analysis(body: SavedAnalysisRequest, store: Store):
    """Runs the Analytics + Visualization Agents and SAVES the results.
    Returns the saved record (status completed, needs_clarification or failed)."""
    return memory.run_saved_analysis(store, body)


@router.get("/analyses")
def list_analyses(store: Store, project_id: Annotated[UUID | None, Query()] = None):
    return memory.list_analyses(store, str(project_id) if project_id else None)


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: UUID, store: Store):
    """Opens a SAVED analysis. This never runs an agent."""
    return memory.analysis_detail(store, str(analysis_id))


@router.post("/analyses/{analysis_id}/insight")
def explain_analysis(analysis_id: UUID, body: InsightBody, store: Store):
    return memory.run_saved_insight(store, str(analysis_id), body.use_ai)


@router.post("/analyses/{analysis_id}/reports")
def create_report(analysis_id: UUID, body: ReportBody, store: Store):
    """Runs the Report Agent, stores the PDF privately, then marks it ready.
    Returns the saved report record (status ready or failed)."""
    return memory.create_saved_report(store, str(analysis_id), body.use_ai, str(body.request_id))


# ---- reports ----------------------------------------------------------------

@router.get("/reports")
def list_reports(store: Store):
    return memory.list_reports(store)


@router.get("/reports/{report_id}/download-link")
def report_download_link(report_id: UUID, store: Store):
    """A NEW one-minute link to the private PDF, made only for its owner."""
    return memory.report_download_link(store, str(report_id))
