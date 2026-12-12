"""Receive one uploaded CSV/XLSX file: save it, check it, profile it.

Shared by the original POST /upload (Weeks 6-9) and the signed-in
POST /app/projects/{project_id}/datasets (Week 10), so both apply exactly
the same rules.
"""
import hashlib
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.analytics import load_dataset, profile_dataset
from app.config import MAX_FILE_BYTES, UPLOAD_DIR


CONTENT_TYPES = {
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def inspect_file(path: Path):
    df = load_dataset(path)
    return profile_dataset(df)


async def receive_dataset_file(
    file: UploadFile, upload_dir: Path = UPLOAD_DIR, dataset_id: str | None = None
) -> dict:
    """Returns dataset_id, filename, suffix, path, size_bytes, sha256, profile.

    dataset_id is normally new and random. Telegram (Week 11) passes an id
    made from the Telegram message, so the same message twice gives the same
    id and is saved only once.

    On any problem the partly written file is deleted and an HTTPException
    with a beginner-friendly message is raised.
    """
    filename = Path(
        (file.filename or "dataset").replace("\\", "/")
    ).name

    suffix = Path(filename).suffix.lower()

    if suffix not in CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only .csv and .xlsx files are supported.",
        )

    if len(filename) > 150:
        raise HTTPException(
            status_code=400,
            detail="Use a filename shorter than 150 characters.",
        )

    dataset_id = dataset_id or str(uuid4())
    path = upload_dir / f"{dataset_id}{suffix}"
    size = 0
    digest = hashlib.sha256()

    try:
        with path.open("wb") as destination:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)

                if size > MAX_FILE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="The file must be 5 MB or smaller.",
                    )

                digest.update(chunk)
                destination.write(chunk)

        if size == 0:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is empty.",
            )

        try:
            profile = await run_in_threadpool(inspect_file, path)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Could not read this dataset. Check the file format, "
                    "UTF-8 CSV encoding, unique column names, and limits "
                    "of 20,000 rows and 60 columns."
                ),
            ) from exc

        return {
            "dataset_id": dataset_id,
            "filename": filename,
            "suffix": suffix,
            "path": path,
            "size_bytes": size,
            "sha256": digest.hexdigest(),
            "profile": profile,
        }

    except Exception:
        path.unlink(missing_ok=True)
        raise


def receive_dataset_bytes(content: bytes, filename: str, dataset_id: str, upload_dir: Path = UPLOAD_DIR) -> dict:
    """Week 12: the same checks for a file that did not come from a browser
    (the scheduler downloads it from Google Drive). Returns the same dict as
    receive_dataset_file and raises the same HTTPException messages."""
    filename = Path(filename.replace("\\", "/")).name
    suffix = Path(filename).suffix.lower()
    if suffix not in CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Only .csv and .xlsx files are supported.")
    if len(filename) > 150:
        raise HTTPException(status_code=400, detail="Use a filename shorter than 150 characters.")
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="The file must be 5 MB or smaller.")
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    path = upload_dir / f"{dataset_id}{suffix}"
    try:
        path.write_bytes(content)
        try:
            profile = inspect_file(path)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Could not read this dataset. Check the file format, "
                    "UTF-8 CSV encoding, unique column names, and limits "
                    "of 20,000 rows and 60 columns."
                ),
            ) from exc
        return {
            "dataset_id": dataset_id,
            "filename": filename,
            "suffix": suffix,
            "path": path,
            "size_bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "profile": profile,
        }
    except Exception:
        path.unlink(missing_ok=True)
        raise
