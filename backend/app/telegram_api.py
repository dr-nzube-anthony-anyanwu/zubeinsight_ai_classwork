"""Week 11: the two Telegram Bot API calls the backend makes.

OpenClaw RECEIVES every Telegram update (it is the only poller). The backend
only SENDS a report PDF with sendDocument and asks getMe which bot the token
belongs to. Sending does not compete with OpenClaw's polling.

The token is part of every Bot API address, so error messages here never
include the URL or the raw exception text.
"""
from dataclasses import dataclass
import logging
import time

import httpx


API = "https://api.telegram.org"
SEND_TIMEOUT = httpx.Timeout(60.0, connect=10.0)
logger = logging.getLogger(__name__)
# httpx logs every request address at INFO level, and a Bot API address
# contains the token. Keep those lines out of any log.
logging.getLogger("httpx").setLevel(logging.WARNING)


@dataclass(frozen=True)
class SendOutcome:
    # sent:    Telegram accepted the message (message_id is its id).
    # retry:   definitely NOT sent (could not connect, 429, 5xx): safe to try again.
    # failed:  Telegram refused (blocked bot, wrong chat...): retrying will not help.
    # unknown: the file left this computer but no answer came back. It MAY
    #          have arrived, so it is never retried automatically.
    kind: str
    message: str
    message_id: int | None = None
    retry_after: float = 0.0


def send_document(token: str, chat_id: int, filename: str, content: bytes, caption: str) -> SendOutcome:
    try:
        with httpx.Client(timeout=SEND_TIMEOUT, trust_env=False) as client:
            response = client.post(
                f"{API}/bot{token}/sendDocument",
                data={"chat_id": str(chat_id), "caption": caption[:1024]},
                files={"document": (filename, content, "application/pdf")},
            )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return SendOutcome("retry", "Could not reach Telegram (no connection).")
    except httpx.WriteTimeout:
        # The upload did not finish, so Telegram cannot have accepted it.
        return SendOutcome("retry", "The upload to Telegram did not finish in time.")
    except httpx.HTTPError:
        # A read timeout or a dropped connection AFTER the upload.
        return SendOutcome("unknown", "Telegram did not answer after the file was sent. It may have arrived.")
    return _outcome(response, "the PDF")


def send_message(token: str, chat_id: int, text: str) -> SendOutcome:
    """Week 12: a plain text message (the scheduled summary). Same outcome
    rules as send_document."""
    try:
        with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), trust_env=False) as client:
            response = client.post(
                f"{API}/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text[:4096], "link_preview_options": {"is_disabled": True}},
            )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return SendOutcome("retry", "Could not reach Telegram (no connection).")
    except httpx.HTTPError:
        return SendOutcome("unknown", "Telegram did not answer after the message was sent. It may have arrived.")
    return _outcome(response, "the message")


def _outcome(response: httpx.Response, what: str) -> SendOutcome:
    try:
        body = response.json()
    except ValueError:
        body = {}

    if response.status_code == 200 and body.get("ok"):
        return SendOutcome("sent", f"Telegram accepted {what}.", message_id=int(body["result"]["message_id"]))

    description = str(body.get("description") or "")[:200]
    if response.status_code == 429:
        wait = float((body.get("parameters") or {}).get("retry_after") or 1)
        return SendOutcome("retry", "Telegram asked us to slow down.", retry_after=wait)
    if response.status_code >= 500:
        return SendOutcome("retry", f"Telegram had a temporary problem ({response.status_code}).")
    if response.status_code == 401:
        return SendOutcome("failed", "The bot token was refused by Telegram. Check the OpenClaw Telegram setup.")
    if response.status_code == 403:
        return SendOutcome("failed", f"Telegram refused: {description or 'the bot cannot message this chat'}. Open the bot and press Start.")
    return SendOutcome("failed", f"Telegram refused {what} ({response.status_code}): {description or 'no reason given'}.")


_bot_cache: dict = {}


def get_me(token: str) -> dict:
    """{'username': ...} for a working token. Cached for 10 minutes."""
    cached = _bot_cache.get(token)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    try:
        with httpx.Client(timeout=httpx.Timeout(10.0), trust_env=False) as client:
            response = client.get(f"{API}/bot{token}/getMe")
        body = response.json()
    except (httpx.HTTPError, ValueError):
        return {"ok": False, "error": "Could not reach Telegram to check the bot."}

    if response.status_code != 200 or not body.get("ok"):
        result = {"ok": False, "error": "Telegram refused the bot token. Check the OpenClaw Telegram setup."}
    else:
        result = {"ok": True, "username": body["result"].get("username")}
    _bot_cache[token] = (time.monotonic() + 600, result)
    return result
