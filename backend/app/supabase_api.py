"""Talks to Supabase (Auth, database, storage) AS THE SIGNED-IN USER.

Every request carries two things:
  * apikey: the project's publishable key (public; identifies the project)
  * Authorization: Bearer <the user's access token> (who is asking)

So Supabase applies Row Level Security to every query, upload and download
made here. This file has no secret / service_role key and cannot bypass RLS.
The backend still checks ownership itself before each step (defence in
depth); RLS is the rule the database enforces even if this code had a bug.
"""
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.config import settings


TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class SupabaseError(Exception):
    """Supabase refused or failed. `status` is the HTTP status to return."""

    def __init__(self, status: int, message: str, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


class NotConfigured(SupabaseError):
    def __init__(self):
        super().__init__(
            503,
            "Supabase is not configured. Set SUPABASE_URL and "
            "SUPABASE_PUBLISHABLE_KEY in backend/.env, then restart the backend.",
        )


class Conflict(SupabaseError):
    """A unique rule was hit, e.g. the same request_id sent twice."""


@dataclass(frozen=True)
class SignedInUser:
    id: str
    email: str | None
    token: str


def configured() -> bool:
    return bool(settings.supabase_url and settings.supabase_publishable_key)


def base_url() -> str:
    if not configured():
        raise NotConfigured()
    return settings.supabase_url.rstrip("/")


def _headers(token: str, extra: dict | None = None) -> dict:
    headers = {
        "apikey": settings.supabase_publishable_key,
        "Authorization": f"Bearer {token}",
    }
    headers.update(extra or {})
    return headers


def _request(method: str, url: str, **kwargs) -> httpx.Response:
    try:
        with httpx.Client(timeout=TIMEOUT) as client:
            return client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise SupabaseError(
            503,
            "Could not reach Supabase. Check the internet connection and SUPABASE_URL.",
        ) from exc


def _error(response: httpx.Response, action: str) -> SupabaseError:
    try:
        body = response.json()
    except ValueError:
        body = {}

    code = str(body.get("code") or body.get("error") or "")
    # Never pass Supabase's raw text to the browser: it can name tables,
    # columns and policies. Keep a short, safe sentence instead.
    if code in ("42703", "42P01", "PGRST204", "PGRST205"):
        # A column or table the code expects does not exist yet.
        return SupabaseError(
            503,
            f"{action}: the database is missing a migration. Apply every file in "
            "supabase/migrations (oldest first) in the Supabase SQL Editor.",
            code,
        )
    if code == "23505":
        return Conflict(409, f"{action}: this was already saved.", code)
    if response.status_code in (401, 403) or code in ("42501", "PGRST301"):
        return SupabaseError(
            403, f"{action}: not allowed for this account.", code
        )
    if response.status_code == 404 or code in ("23503", "not_found"):
        return SupabaseError(404, f"{action}: not found.", code)
    return SupabaseError(502, f"{action}: Supabase returned an error ({response.status_code}).", code)


def verify_token(token: str) -> SignedInUser:
    """Ask Supabase Auth who owns this token. Never trust the browser's word.

    Supabase checks the signature, the expiry and that the session was not
    signed out, so a forged or old token is refused here.
    """
    url = f"{base_url()}/auth/v1/user"
    response = _request("GET", url, headers=_headers(token))

    if response.status_code != 200:
        raise SupabaseError(401, "Your sign-in has expired or is not valid. Sign in again.")

    data = response.json()
    return SignedInUser(id=str(data["id"]), email=data.get("email"), token=token)


@dataclass(frozen=True)
class Session:
    """A Supabase sign-in session. The refresh token is a credential: keep it
    private, never log it, never send it to a browser or into a chat."""
    user_id: str
    email: str | None
    access_token: str
    refresh_token: str
    expires_at: int   # Unix seconds


class SessionEnded(SupabaseError):
    """The session was signed out, expired or already replaced."""


def refresh_session(refresh_token: str) -> Session:
    """Swap a refresh token for a NEW access token AND a new refresh token.

    Supabase refresh tokens work once: after this call the old one is spent,
    so the caller must save the new one straight away.
    """
    response = _request(
        "POST",
        f"{base_url()}/auth/v1/token",
        params={"grant_type": "refresh_token"},
        json={"refresh_token": refresh_token},
        headers={"apikey": settings.supabase_publishable_key},
    )
    if response.status_code in (400, 401, 403):
        raise SessionEnded(401, "This sign-in session has ended. Connect Telegram again from the dashboard.")
    if response.status_code != 200:
        raise _error(response, "Refreshing the sign-in")

    data = response.json()
    user = data.get("user") or {}
    return Session(
        user_id=str(user["id"]),
        email=user.get("email"),
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_at=int(data["expires_at"]),
    )


def sign_out_session(access_token: str) -> None:
    """End ONE session (scope=local): the browser stays signed in."""
    try:
        _request(
            "POST",
            f"{base_url()}/auth/v1/logout",
            params={"scope": "local"},
            headers=_headers(access_token),
        )
    except SupabaseError:
        # Best effort: the session is forgotten locally either way, and it
        # expires on its own.
        pass


class UserDatabase:
    """Database and storage calls made with ONE user's token."""

    def __init__(self, user: SignedInUser):
        self.user = user
        self.rest = f"{base_url()}/rest/v1"
        self.storage = f"{base_url()}/storage/v1"

    # ---- tables (PostgREST) -------------------------------------------------

    def select(self, table: str, params: dict, action: str) -> list[dict]:
        response = _request(
            "GET", f"{self.rest}/{table}", params=params, headers=_headers(self.user.token)
        )
        if response.status_code != 200:
            raise _error(response, action)
        return response.json()

    def insert(self, table: str, row: dict, action: str) -> dict:
        response = _request(
            "POST",
            f"{self.rest}/{table}",
            json=row,
            headers=_headers(self.user.token, {"Prefer": "return=representation"}),
        )
        if response.status_code not in (200, 201):
            raise _error(response, action)
        rows = response.json()
        if not rows:
            raise SupabaseError(403, f"{action}: not allowed for this account.")
        return rows[0]

    def update(self, table: str, filters: dict, values: dict, action: str) -> list[dict]:
        """Returns the rows actually changed. [] means none matched (or RLS hid them)."""
        response = _request(
            "PATCH",
            f"{self.rest}/{table}",
            params=filters,
            json=values,
            headers=_headers(self.user.token, {"Prefer": "return=representation"}),
        )
        if response.status_code != 200:
            raise _error(response, action)
        return response.json()

    def delete(self, table: str, filters: dict, action: str) -> list[dict]:
        """Returns the rows actually deleted. [] means none matched (or RLS hid them)."""
        response = _request(
            "DELETE",
            f"{self.rest}/{table}",
            params=filters,
            headers=_headers(self.user.token, {"Prefer": "return=representation"}),
        )
        if response.status_code != 200:
            raise _error(response, action)
        return response.json()

    # ---- private storage buckets --------------------------------------------

    def upload(self, bucket: str, path: str, content: bytes, content_type: str) -> None:
        response = _request(
            "POST",
            f"{self.storage}/object/{bucket}/{quote(path)}",
            content=content,
            # x-upsert false: never overwrite an existing file by accident.
            headers=_headers(self.user.token, {"Content-Type": content_type, "x-upsert": "false"}),
        )
        if response.status_code not in (200, 201):
            raise _error(response, "Saving the file")

    def download(self, bucket: str, path: str) -> bytes:
        response = _request(
            "GET",
            f"{self.storage}/object/authenticated/{bucket}/{quote(path)}",
            headers=_headers(self.user.token),
        )
        if response.status_code != 200:
            raise _error(response, "Reading the stored file")
        return response.content

    def remove(self, bucket: str, paths: list[str]) -> None:
        if not paths:
            return
        response = _request(
            "DELETE",
            f"{self.storage}/object/{bucket}",
            json={"prefixes": paths},
            headers=_headers(self.user.token),
        )
        if response.status_code != 200:
            raise _error(response, "Removing the stored file")

    def signed_url(
        self, bucket: str, path: str, expires_in: int, download_name: str | None = None
    ) -> str:
        """A short-lived link to ONE private file. Made fresh each time; never saved."""
        response = _request(
            "POST",
            f"{self.storage}/object/sign/{bucket}/{quote(path)}",
            json={"expiresIn": expires_in},
            headers=_headers(self.user.token),
        )
        if response.status_code != 200:
            raise _error(response, "Preparing the download link")

        signed = response.json().get("signedURL") or response.json().get("signedUrl")
        if not signed:
            raise SupabaseError(502, "Preparing the download link: no link was returned.")

        url = f"{self.storage}{signed}" if signed.startswith("/") else signed
        if download_name:
            separator = "&" if "?" in url else "?"
            url += f"{separator}download={quote(download_name)}"
        return url
