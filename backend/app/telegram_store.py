"""Week 11: the backend's PRIVATE record of who each Telegram user is.

This lives in the backend's local SQLite file (backend/storage/zanyra.db),
not in Supabase, because it holds credentials:

  telegram_link_codes  one-time codes made on the dashboard. Only a SHA-256
                       hash of each code is stored, never the code itself.
  telegram_links       Telegram user id -> ZANYRA Mini account, plus that
                       account's dedicated "Telegram" sign-in session and the
                       conversation's selected project and dataset.

A sign-in session is a credential: whoever has the refresh token can act as
that user (but only as that user; Row Level Security still applies). It is
never logged, never returned by any route and never sent into a chat.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import sqlite3

from app import storage
from app.supabase_api import Session


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def initialize() -> None:
    with storage.connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_link_codes (
                code_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                email TEXT,
                refresh_token TEXT NOT NULL,
                access_token TEXT NOT NULL,
                access_expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_links (
                telegram_user_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE,
                email TEXT,
                telegram_username TEXT,
                refresh_token TEXT NOT NULL,
                access_token TEXT NOT NULL,
                access_expires_at INTEGER NOT NULL,
                linked_at TEXT NOT NULL,
                selected_project_id TEXT,
                selected_dataset_id TEXT
            )
            """
        )


# ---- one-time linking codes -------------------------------------------------

def replace_code(code_hash: str, session: Session, expires_at: str) -> list[dict]:
    """Save a new code for this user. Returns the user's EARLIER unused codes
    (now deleted), so their sessions can be signed out."""
    with storage.connect() as connection:
        old = connection.execute(
            "DELETE FROM telegram_link_codes WHERE user_id = ? RETURNING *",
            (session.user_id,),
        ).fetchall()
        connection.execute(
            """
            INSERT INTO telegram_link_codes (code_hash, user_id, email, refresh_token,
                access_token, access_expires_at, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (code_hash, session.user_id, session.email, session.refresh_token,
             session.access_token, session.expires_at, now_iso(), expires_at),
        )
    return [dict(row) for row in old]


def take_code(code_hash: str) -> dict | None:
    """Use a code. DELETE ... RETURNING is one atomic step, so two messages
    with the same code cannot both succeed. Expired codes are returned too,
    so the caller can say "expired" and sign out the session."""
    with storage.connect() as connection:
        row = connection.execute(
            "DELETE FROM telegram_link_codes WHERE code_hash = ? RETURNING *",
            (code_hash,),
        ).fetchone()
    return dict(row) if row else None


def pending_code(user_id: str) -> dict | None:
    with storage.connect() as connection:
        row = connection.execute(
            "SELECT expires_at, created_at FROM telegram_link_codes WHERE user_id = ? AND expires_at > ?",
            (user_id, now_iso()),
        ).fetchone()
    return dict(row) if row else None


def delete_codes(user_id: str) -> list[dict]:
    with storage.connect() as connection:
        rows = connection.execute(
            "DELETE FROM telegram_link_codes WHERE user_id = ? RETURNING *", (user_id,)
        ).fetchall()
    return [dict(row) for row in rows]


# ---- links ------------------------------------------------------------------

def link_for_telegram(telegram_user_id: str) -> dict | None:
    with storage.connect() as connection:
        row = connection.execute(
            "SELECT * FROM telegram_links WHERE telegram_user_id = ?", (telegram_user_id,)
        ).fetchone()
    return dict(row) if row else None


def link_for_user(user_id: str) -> dict | None:
    with storage.connect() as connection:
        row = connection.execute(
            "SELECT * FROM telegram_links WHERE user_id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


def create_link(telegram_user_id: str, telegram_username: str | None, code: dict) -> list[dict]:
    """Link this Telegram user to the code's account, using the code's
    session. One Telegram account per app account and vice versa: an earlier
    link of the same app account is replaced. Returns replaced links."""
    with storage.connect() as connection:
        replaced = connection.execute(
            "DELETE FROM telegram_links WHERE user_id = ? OR telegram_user_id = ? RETURNING *",
            (code["user_id"], telegram_user_id),
        ).fetchall()
        connection.execute(
            """
            INSERT INTO telegram_links (telegram_user_id, user_id, email, telegram_username,
                refresh_token, access_token, access_expires_at, linked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (telegram_user_id, code["user_id"], code["email"], telegram_username,
             code["refresh_token"], code["access_token"], code["access_expires_at"], now_iso()),
        )
    return [dict(row) for row in replaced]


def save_session(telegram_user_id: str, session: Session) -> None:
    """Supabase refresh tokens work once: the new pair is saved at once."""
    with storage.connect() as connection:
        connection.execute(
            """
            UPDATE telegram_links SET refresh_token = ?, access_token = ?, access_expires_at = ?
            WHERE telegram_user_id = ?
            """,
            (session.refresh_token, session.access_token, session.expires_at, telegram_user_id),
        )


class _LockedLink:
    """One link, read while holding SQLite's write lock (see locked_link)."""

    def __init__(self, connection, telegram_user_id: str):
        self.connection = connection
        self.telegram_user_id = telegram_user_id
        self.finished = False
        row = connection.execute(
            "SELECT * FROM telegram_links WHERE telegram_user_id = ?", (telegram_user_id,)
        ).fetchone()
        self.link = dict(row) if row else None

    def _commit(self) -> None:
        self.connection.execute("COMMIT")
        self.finished = True

    def save_session(self, session: Session) -> None:
        """Supabase refresh tokens work once: the new pair is saved at once."""
        self.connection.execute(
            """
            UPDATE telegram_links SET refresh_token = ?, access_token = ?, access_expires_at = ?
            WHERE telegram_user_id = ?
            """,
            (session.refresh_token, session.access_token, session.expires_at, self.telegram_user_id),
        )
        self._commit()

    def delete(self) -> None:
        """Committed at once, so it stays deleted even if an error follows."""
        self.connection.execute("DELETE FROM telegram_links WHERE telegram_user_id = ?", (self.telegram_user_id,))
        self._commit()


@contextmanager
def locked_link(telegram_user_id: str):
    """Week 12: read (and maybe refresh) a link while holding SQLite's write
    lock. The backend and the scheduler are two programs sharing one link;
    without this, both could spend the same one-time refresh token."""
    connection = sqlite3.connect(storage.DATABASE_PATH, timeout=30, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("BEGIN IMMEDIATE")
        locked = _LockedLink(connection, telegram_user_id)
        try:
            yield locked
        except BaseException:
            if not locked.finished:
                connection.execute("ROLLBACK")
            raise
        if not locked.finished:
            connection.execute("COMMIT")
    finally:
        connection.close()


def all_links() -> list[dict]:
    """Week 12: every linked account. The scheduler works for these only,
    because a link's session is how it can act as that account."""
    with storage.connect() as connection:
        rows = connection.execute(
            "SELECT telegram_user_id, user_id, email, telegram_username FROM telegram_links"
        ).fetchall()
    return [dict(row) for row in rows]


def select(telegram_user_id: str, project_id: str | None, dataset_id: str | None) -> None:
    with storage.connect() as connection:
        connection.execute(
            "UPDATE telegram_links SET selected_project_id = ?, selected_dataset_id = ? WHERE telegram_user_id = ?",
            (project_id, dataset_id, telegram_user_id),
        )


def delete_link(*, telegram_user_id: str | None = None, user_id: str | None = None) -> dict | None:
    with storage.connect() as connection:
        if telegram_user_id is not None:
            row = connection.execute(
                "DELETE FROM telegram_links WHERE telegram_user_id = ? RETURNING *", (telegram_user_id,)
            ).fetchone()
        else:
            row = connection.execute(
                "DELETE FROM telegram_links WHERE user_id = ? RETURNING *", (user_id,)
            ).fetchone()
    return dict(row) if row else None
