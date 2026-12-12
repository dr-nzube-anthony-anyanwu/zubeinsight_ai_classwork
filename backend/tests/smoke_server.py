"""Exercise a real Uvicorn server and persistence across a restart, in temporary storage."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx


SERVER_RUNNER = """
import os
from pathlib import Path
import threading
import time
import uvicorn

server = uvicorn.Server(uvicorn.Config('app.main:app', host='127.0.0.1', port=int(os.environ['SMOKE_PORT'])))
def stop_when_requested():
    while not Path(os.environ['SMOKE_STOP']).exists():
        time.sleep(0.1)
    server.should_exit = True
threading.Thread(target=stop_when_requested, daemon=True).start()
server.run()
"""


def main():
    backend = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        env = dict(os.environ, STORAGE_DIR=directory, OPENROUTER_API_KEY="", OPENROUTER_MODEL="")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        command = [sys.executable, "-u", "-c", SERVER_RUNNER]
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)) as client:
            dataset_id = artifacts = report_url = None
            for attempt in range(2):
                log_path = Path(directory) / f"server-{attempt}.log"
                stop_path = Path(directory) / f"stop-{attempt}"
                env.update(SMOKE_PORT=str(port), SMOKE_STOP=str(stop_path))
                with log_path.open("w") as log:
                    process = subprocess.Popen(command, cwd=backend, env=env, stdout=log, stderr=subprocess.STDOUT)
                    try:
                        deadline = time.monotonic() + 120
                        while True:
                            if process.poll() is not None:
                                raise RuntimeError(log_path.read_text())
                            try:
                                response = client.get("/health", timeout=2)
                                response.raise_for_status()
                                break
                            except httpx.TransportError:
                                if time.monotonic() >= deadline:
                                    raise RuntimeError("Server startup timed out: " + log_path.read_text())
                                time.sleep(0.25)
                        if attempt == 0:
                            assert client.get("/docs").status_code == 200
                            upload = client.post("/upload", files={"file": ("smoke.csv", b"service,revenue\nLab,50\nConsultation,100\n")})
                            upload.raise_for_status()
                            dataset_id = upload.json()["dataset_id"]
                            result = client.post("/analyze", json={"dataset_id": dataset_id})
                            result.raise_for_status()
                            assert result.json()["analytics"]["total_revenue"] == 150
                            print("PASS: live startup, health, docs, CSV upload, analysis", flush=True)
                            chart = client.post("/agents/visualization", json={
                                "task_id": "smoke", "dataset_id": dataset_id, "chart_type": "bar",
                                "value_column": "revenue", "category_column": "service"})
                            chart.raise_for_status()
                            artifacts = chart.json()["result"]["artifacts"]
                            print("PASS: Visualization Agent bar chart", flush=True)
                            insight = client.post("/agents/insight", json={
                                "task_id": "smoke", "dataset_id": dataset_id,
                                "value_column": "revenue", "category_column": "service"})
                            insight.raise_for_status()
                            insight = insight.json()["result"]
                            assert insight["mode"] == "local"
                            assert insight["facts"][0]["text"] == "The analysis included 2 records. Total revenue: 150."
                            print("PASS: Insight Agent facts (AI off)", flush=True)
                            report = client.post("/agents/report", json={
                                "task_id": "smoke", "dataset_id": dataset_id,
                                "value_column": "revenue", "category_column": "service"})
                            report.raise_for_status()
                            report = report.json()["result"]
                            assert report["mode"] == "local"
                            assert report["kpis"][1] == {"metric": "Total revenue", "value": "150"}
                            report_url = report["artifacts"][0]["download_url"]
                            print("PASS: Report Agent PDF (AI off)", flush=True)
                        for artifact in artifacts:
                            download = client.get(artifact["download_url"])
                            download.raise_for_status()
                            assert download.headers["content-type"].startswith(artifact["media_type"])
                        assert download.content.startswith(b"\x89PNG")
                        saved = client.get(f"/datasets/{dataset_id}")
                        saved.raise_for_status()
                        assert saved.json()["result"]["analytics"]["total_revenue"] == 150
                        assert client.get("/history").json()[0]["analyzed"]
                        pdf = client.get(f"/reports/{dataset_id}")
                        pdf.raise_for_status()
                        assert pdf.content.startswith(b"%PDF-")
                        agent_pdf = client.get(report_url)
                        agent_pdf.raise_for_status()
                        assert agent_pdf.content.startswith(b"%PDF-")
                        print(f"PASS: {'restarted' if attempt else 'running'} server history, saved results, PDFs, chart downloads", flush=True)
                    finally:
                        stop_path.touch()
                        try:
                            process.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            if os.name == "nt":
                                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                            else:
                                process.kill()
                            process.wait(timeout=10)
    print("PASS: temporary data removed; server stopped", flush=True)


if __name__ == "__main__":
    main()
