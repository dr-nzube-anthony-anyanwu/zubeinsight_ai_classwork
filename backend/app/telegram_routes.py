"""Week 11 routes.

/telegram/...       Called ONLY by this project's OpenClaw plugin. Each call
                    carries X-Zanyra-Bridge-Secret (a random secret both sides
                    read from this computer) and the Telegram user id that the
                    plugin took from OpenClaw's trusted context. Browsers
                    cannot send that header: CORS does not allow it.

/app/telegram/...   Called by the signed-in dashboard (Bearer token, as in
                    Week 10): connect, disconnect, status and the activity list.
"""
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app import telegram_service as service
from app.memory_routes import Store


# ---- the bridge: OpenClaw plugin only ---------------------------------------

def require_bridge(x_zanyra_bridge_secret: Annotated[str | None, Header()] = None) -> None:
    expected = service.bridge_secret()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="The Telegram bridge is not set up. Run integrations\\openclaw\\install-week11-plugin.ps1.",
        )
    if not x_zanyra_bridge_secret or not secrets.compare_digest(x_zanyra_bridge_secret, expected):
        raise HTTPException(status_code=401, detail="Only this project's OpenClaw plugin may call this route.")


bridge = APIRouter(
    prefix="/telegram",
    tags=["Week 11: Telegram bridge (OpenClaw plugin only)"],
    dependencies=[Depends(require_bridge)],
)

# A Telegram user id is a number. It comes from OpenClaw's trusted context.
TelegramUserId = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]
EventKey = Annotated[str, Field(min_length=1, max_length=120)]


class Caller(BaseModel):
    model_config = ConfigDict(extra="forbid")
    telegram_user_id: TelegramUserId


class LinkBody(Caller):
    code: str = Field(min_length=6, max_length=40)
    telegram_username: str | None = Field(default=None, max_length=64)


class ProjectBody(Caller):
    project: str = Field(min_length=1, max_length=100)
    create: bool = False


class AnalyseBody(Caller):
    event_key: EventKey
    dataset_id: UUID | None = None
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    remove_duplicates: bool | None = None
    run_again: bool = False


class AnalysisBody(Caller):
    analysis: str = Field(min_length=6, max_length=40)


class DeliverBody(AnalysisBody):
    event_key: EventKey
    send_again: bool = False
    use_ai: bool = True


class MessageBody(Caller):
    direction: str = Field(pattern=r"^(in|out)$")
    text: str = Field(max_length=4096)
    message_id: int | None = None


@bridge.post("/link")
def link(body: LinkBody):
    return {"reply": service.redeem_code(body.telegram_user_id, body.telegram_username, body.code)}


@bridge.post("/context")
def context(body: Caller):
    return service.context(body.telegram_user_id)


@bridge.post("/projects/select")
def select_project(body: ProjectBody):
    return service.select_project(body.telegram_user_id, body.project, body.create)


@bridge.post("/datasets", status_code=201)
async def save_dataset(
    telegram_user_id: Annotated[str, Form(pattern=r"^[0-9]{1,20}$")],
    event_key: Annotated[str, Form(min_length=1, max_length=120)],
    file: Annotated[UploadFile, File()],
    project_id: Annotated[UUID | None, Form()] = None,
):
    try:
        return await service.save_dataset(
            telegram_user_id, file, event_key, str(project_id) if project_id else None
        )
    finally:
        await file.close()


@bridge.post("/analyses")
def analyse(body: AnalyseBody):
    return service.analyse(body.telegram_user_id, body)


@bridge.post("/analyses/status")
def analysis_status(body: AnalysisBody):
    return service.analysis_status(body.telegram_user_id, body.analysis)


@bridge.post("/reports/deliver")
def deliver_report(body: DeliverBody):
    return service.deliver_report(
        body.telegram_user_id, body.analysis, body.event_key, body.send_again, body.use_ai
    )


@bridge.post("/messages")
def log_message(body: MessageBody):
    return {"logged": service.log_message(body.telegram_user_id, body.direction, body.text, body.message_id)}


@bridge.post("/unlink")
def unlink(body: Caller):
    return {"reply": service.unlink_from_telegram(body.telegram_user_id)}


# ---- the dashboard (signed in) ----------------------------------------------

dashboard = APIRouter(prefix="/app/telegram", tags=["Week 11: Telegram on the dashboard"])


class LinkCodeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The refresh token of a NEW session the browser made by asking for the
    # password again. It becomes Telegram's own session (a second device).
    refresh_token: str = Field(min_length=10, max_length=2000)


@dashboard.get("/status")
def status(store: Store):
    return service.dashboard_status(store)


@dashboard.post("/link-code")
def link_code(body: LinkCodeBody, store: Store):
    return service.create_link_code(store.db.user, body.refresh_token)


@dashboard.post("/unlink")
def unlink_dashboard(store: Store):
    return service.unlink_from_dashboard(store)


@dashboard.get("/activity")
def activity(store: Store, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    return store.list_events(limit=limit)
