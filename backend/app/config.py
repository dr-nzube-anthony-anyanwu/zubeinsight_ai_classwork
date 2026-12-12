import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent

# This project's OpenClaw keeps its files outside the project folder. The
# location follows the same rule as integrations/openclaw/machine-root.ps1:
# ZANYRA_OPENCLAW_ROOT, else machine-root.txt, else %LOCALAPPDATA%. The bot
# token and the bridge secret are read from its state folder, so neither has
# to be copied into this project.
def _openclaw_root() -> Path:
    override = os.environ.get("ZANYRA_OPENCLAW_ROOT", "").strip()
    if not override:
        pointer = BACKEND_DIR.parent / "integrations" / "openclaw" / "machine-root.txt"
        if pointer.is_file():
            override = pointer.read_text(encoding="utf-8-sig").strip()
    if override:
        return Path(override)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "zanyra-mini" / "openclaw"


OPENCLAW_STATE_DIR = _openclaw_root() / "state"


class Settings(BaseSettings):
    # The dashboard address(es) the browser may call this API from (CORS).
    # Week 13: one or more, separated by commas, for example
    #   FRONTEND_ORIGIN=https://zanyra-mini.vercel.app,http://localhost:3041
    # Write each exactly as the browser shows it: https://, no slash at the end.
    # The FIRST one is the dashboard address used in links (Telegram replies).
    frontend_origin: str = "http://localhost:3041"
    storage_dir: Path = BACKEND_DIR / "storage"

    # Week 13: the Weeks 6-9 routes (/upload, /analyze, /agents/..., /history,
    # /charts/..., /datasets/..., /reports/...) need NO sign-in, and /analyze and
    # the Insight Agent spend OUR OpenRouter credit. Handy on a laptop for Swagger;
    # dangerous on the internet. Render sets OPEN_DEMO_ROUTES=false (render.yaml),
    # so there only the signed-in /app/... routes (the dashboard's) answer.
    open_demo_routes: bool = True

    openrouter_api_key: str = ""
    openrouter_model: str = ""

    telegram_bot_token: str = ""
    telegram_allowed_chat_id: str = ""

    # Week 10: Supabase (Auth, database, storage). Both values are PUBLIC by
    # design: the publishable key only works together with a signed-in user's
    # token, and Row Level Security decides what that user may do. The backend
    # never needs the secret / service_role key, so it never bypasses RLS.
    supabase_url: str = ""
    supabase_publishable_key: str = ""

    # Week 11: Telegram Analytics Assistant.
    # The bot that sends report PDFs. The file OpenClaw saved is used first,
    # so the backend always sends from the SAME bot the students talk to;
    # TELEGRAM_BOT_TOKEN is only the fallback when that file does not exist.
    telegram_bot_token_file: Path = OPENCLAW_STATE_DIR / "telegram-token.txt"
    # Proves a request came from OUR OpenClaw plugin, not from any program on
    # this computer. Created by integrations/openclaw/install-week11-plugin.ps1.
    telegram_bridge_secret: str = ""
    telegram_bridge_secret_file: Path = OPENCLAW_STATE_DIR / "zanyra-bridge-secret.txt"
    openclaw_gateway_port: int = 19789

    # Week 12: Autonomous analytics. The two Google files are PRIVATE and
    # live in backend/.secrets/ (ignored by Git). A relative path here is
    # read from the backend folder, whichever folder the terminal is in.
    google_oauth_client_file: Path = Path(".secrets/google-oauth-client.json")
    google_oauth_token_file: Path = Path(".secrets/google-token.json")
    # Not secret: who owns the Google connection, and the Drive ids the
    # bootstrap helper recorded.
    google_connection_file: Path = Path(".secrets/google-connection.json")
    automation_timezone: str = "Africa/Lagos"
    # How often the scheduler looks for due work, in seconds.
    scheduler_poll_seconds: int = 30

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def frontend_origins(self) -> list[str]:
        """Every allowed dashboard address, cleaned: no spaces, no end slash."""
        origins = [part.strip().rstrip("/") for part in self.frontend_origin.split(",")]
        return [origin for origin in origins if origin] or ["http://localhost:3041"]

    @property
    def dashboard_url(self) -> str:
        """The main dashboard address, for links we send to people."""
        return self.frontend_origins[0]


settings = Settings()

STORAGE_DIR = settings.storage_dir.expanduser().resolve()
UPLOAD_DIR = STORAGE_DIR / "uploads"
CHART_DIR = STORAGE_DIR / "charts"
REPORT_DIR = STORAGE_DIR / "reports"
DATABASE_PATH = STORAGE_DIR / "zanyra.db"

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 60

# A saved run still "running" / "generating" after this long was interrupted
# (for example, the backend was stopped) and is shown as failed.
STALE_RUN_MINUTES = 10

# Week 11: a Telegram linking code works once, for this many minutes.
TELEGRAM_LINK_CODE_MINUTES = 10


def backend_path(path: Path) -> Path:
    """A setting's path, read from the backend folder when it is relative."""
    path = Path(path).expanduser()
    return path if path.is_absolute() else (BACKEND_DIR / path)


# Week 12: the scheduler writes "I am alive" here after every check, so the
# dashboard can tell whether the alarm clock is running.
SCHEDULER_HEARTBEAT_FILE = STORAGE_DIR / "scheduler-heartbeat.json"
