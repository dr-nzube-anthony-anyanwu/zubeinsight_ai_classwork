import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from app.config import CHART_DIR, DATABASE_PATH, REPORT_DIR, STORAGE_DIR, UPLOAD_DIR


@contextmanager
def connect():
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_storage():
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    with connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                created_at TEXT NOT NULL,
                profile_json TEXT NOT NULL,
                result_json TEXT
            )
            """
        )


def save_dataset(dataset_id, filename, profile):
    created_at = datetime.now(timezone.utc).isoformat()

    with connect() as connection:
        connection.execute(
            """
            INSERT INTO datasets (
                id, filename, created_at, profile_json
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                dataset_id,
                filename,
                created_at,
                json.dumps(profile, allow_nan=False),
            ),
        )


def get_dataset(dataset_id):
    with connect() as connection:
        row = connection.execute(
            "SELECT * FROM datasets WHERE id = ?",
            (dataset_id,),
        ).fetchone()

    if row is None:
        return None

    return {
        "id": row["id"],
        "filename": row["filename"],
        "created_at": row["created_at"],
        "profile": json.loads(row["profile_json"]),
        "result": (
            json.loads(row["result_json"])
            if row["result_json"]
            else None
        ),
    }


def save_result(dataset_id, result):
    with connect() as connection:
        connection.execute(
            """
            UPDATE datasets
            SET result_json = ?
            WHERE id = ?
            """,
            (
                json.dumps(result, allow_nan=False),
                dataset_id,
            ),
        )


def list_datasets():
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT id, filename, created_at,
                   result_json IS NOT NULL AS analyzed
            FROM datasets
            ORDER BY created_at DESC
            LIMIT 30
            """
        ).fetchall()

    return [
        {
            "id": row["id"],
            "filename": row["filename"],
            "created_at": row["created_at"],
            "analyzed": bool(row["analyzed"]),
        }
        for row in rows
    ]


def chart_path(chart_id, file_format):
    # chart_id is a server-made UUID and file_format is "html" or "png",
    # so the path always stays inside CHART_DIR.
    return CHART_DIR / f"{chart_id}.{file_format}"


def save_chart(chart_id, files):
    """Save every format or none of them."""
    written = []

    try:
        for file_format, content in files.items():
            path = chart_path(chart_id, file_format)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(content)
            os.replace(temporary, path)
            written.append(path)
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise


def report_path(report_id):
    # report_id is a server-made UUID, so the path stays inside REPORT_DIR.
    return REPORT_DIR / f"{report_id}.pdf"


def save_report(report_id, content: bytes):
    """Write the whole PDF or nothing (no half-written file is served)."""
    path = report_path(report_id)
    temporary = path.with_suffix(".tmp")

    try:
        temporary.write_bytes(content)
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
