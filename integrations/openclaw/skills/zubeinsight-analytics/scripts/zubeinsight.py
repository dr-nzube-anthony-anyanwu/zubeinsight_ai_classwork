"""Command-line bridge between this project's OpenClaw agent and the ZANYRA Mini backend.

The agent runs this script; it calls the local FastAPI backend and prints a short
JSON summary. Reports and charts are saved under this project's OpenClaw
workspace so the agent can attach them to its Telegram reply.
"""
import argparse
import base64
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

import httpx


API_URL = os.environ.get("ZUBEINSIGHT_API_URL", "http://127.0.0.1:8041")
OPENCLAW_ROOT = Path(os.environ["LOCALAPPDATA"]) / "zanyra-mini" / "openclaw"
OUTPUT_DIR = OPENCLAW_ROOT / "workspace" / "zubeinsight"
# Telegram attachments reach the agent as media://inbound/<id> references,
# stored under this project's OpenClaw state folder.
INBOUND_MEDIA_DIR = (
    Path(os.environ.get("OPENCLAW_STATE_DIR", OPENCLAW_ROOT / "state"))
    / "media"
    / "inbound"
)
SUPPORTED_SUFFIXES = {".csv", ".xlsx"}


class BridgeError(Exception):
    pass


def client():
    # trust_env=False keeps system proxies away from this loopback-only API.
    return httpx.Client(base_url=API_URL, timeout=120, trust_env=False)


def request(method, path, **kwargs):
    try:
        with client() as http:
            response = http.request(method, path, **kwargs)
    except httpx.ConnectError as exc:
        raise BridgeError(
            f"The ZubeInsight backend is not running at {API_URL}. "
            "Start it on this computer, then try again."
        ) from exc

    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise BridgeError(f"Backend error {response.status_code}: {detail}")

    return response


def output_dir():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR


def summarize_profile(profile):
    return {
        "rows": profile["rows"],
        "columns": profile["columns"],
        "column_names": profile["column_names"],
        "duplicate_rows": profile["duplicate_rows"],
        "missing_cells": sum(profile["missing_values"].values()),
    }


def resolve_path(path):
    prefix = "media://inbound/"

    if not path.lower().startswith(prefix):
        return Path(path).expanduser()

    media_id = unquote(path[len(prefix):])

    if not media_id or media_id in {".", ".."} or any(
        character in media_id for character in "/\\\0"
    ):
        raise BridgeError(f"Invalid media reference: {path}")

    return INBOUND_MEDIA_DIR / media_id


def upload(path):
    file_path = resolve_path(path)

    if not file_path.is_file():
        raise BridgeError(f"File not found: {file_path}")

    if file_path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise BridgeError("Only .csv and .xlsx files are supported.")

    with file_path.open("rb") as handle:
        data = request(
            "POST",
            "/upload",
            files={"file": (file_path.name, handle)},
        ).json()

    return {
        "dataset_id": data["dataset_id"],
        "filename": data["filename"],
        "profile": summarize_profile(data["profile"]),
    }


def analyze(dataset_id, remove_duplicates):
    data = request(
        "POST",
        "/analyze",
        json={
            "dataset_id": dataset_id,
            "remove_duplicates": remove_duplicates,
        },
    ).json()

    analytics = data["analytics"]
    summary = {
        "dataset_id": data["dataset_id"],
        "filename": data["filename"],
        "explanation": data["insights"]["text"],
        "explanation_mode": data["insights"]["mode"],
        "cleaning_actions": data["cleaning_actions"],
        "rows_analyzed": analytics["rows_analyzed"],
        "total_revenue": analytics["total_revenue"],
        "revenue_by_service": analytics["revenue_by_service"][:10],
        "numeric_statistics": analytics["numeric_statistics"],
        "chart_path": None,
    }

    if data["chart_png_base64"]:
        chart_path = output_dir() / f"chart-{dataset_id}.png"
        chart_path.write_bytes(base64.b64decode(data["chart_png_base64"]))
        summary["chart_path"] = str(chart_path)

    return summary


def report(dataset_id):
    pdf = request("GET", f"/reports/{dataset_id}").content
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report_path = output_dir() / f"zubeinsight-report-{stamp}.pdf"
    report_path.write_bytes(pdf)
    return {"dataset_id": dataset_id, "report_path": str(report_path)}


def run(path, remove_duplicates):
    uploaded = upload(path)
    dataset_id = uploaded["dataset_id"]
    analysis = analyze(dataset_id, remove_duplicates)
    analysis["profile"] = uploaded["profile"]
    analysis["report_path"] = report(dataset_id)["report_path"]
    return analysis


def history():
    return request("GET", "/history").json()[:10]


def health():
    return request("GET", "/health").json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("health", help="Check that the backend is running.")
    commands.add_parser("history", help="List the 10 most recent datasets.")

    upload_parser = commands.add_parser("upload", help="Upload a CSV/XLSX file.")
    upload_parser.add_argument("path")

    analyze_parser = commands.add_parser("analyze", help="Analyse an uploaded dataset.")
    analyze_parser.add_argument("dataset_id")
    analyze_parser.add_argument("--remove-duplicates", action="store_true")

    report_parser = commands.add_parser("report", help="Save the PDF report.")
    report_parser.add_argument("dataset_id")

    run_parser = commands.add_parser("run", help="Upload, analyse and save the report.")
    run_parser.add_argument("path")
    run_parser.add_argument("--remove-duplicates", action="store_true")

    args = parser.parse_args()

    try:
        if args.command == "health":
            result = health()
        elif args.command == "history":
            result = history()
        elif args.command == "upload":
            result = upload(args.path)
        elif args.command == "analyze":
            result = analyze(args.dataset_id, args.remove_duplicates)
        elif args.command == "report":
            result = report(args.dataset_id)
        else:
            result = run(args.path, args.remove_duplicates)
    except BridgeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1

    print(json.dumps({"ok": True, "result": result}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
