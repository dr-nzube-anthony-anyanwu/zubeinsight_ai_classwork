"""LIVE Week 10 check against the REAL Supabase project and the RUNNING backend.

Not a unit test (it is not named test_*.py): it creates real rows and files.
It is the classroom's Demonstration A and B, done through ordinary user
requests:

    A: sign in, create a project, upload, analyse, save a report, reopen,
       download the stored PDF.
    B: cannot list, open, attach to or download any of A's work, through the
       backend AND directly through Supabase's own REST and storage APIs.

Before running:
  1. Apply supabase/migrations/*.sql in the Supabase SQL Editor.
  2. Fill SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in backend/.env.
  3. Create two CONFIRMED test accounts (Account A and Account B).
  4. Start the backend:  .\\start-backend.ps1

Run (from the project folder):
  .venv\\Scripts\\python.exe backend\\tests\\supabase_live_check.py
It asks for the two accounts' e-mail and password (typed, not saved), or
reads ZANYRA_A_EMAIL, ZANYRA_A_PASSWORD, ZANYRA_B_EMAIL, ZANYRA_B_PASSWORD.
"""
import getpass
import os
import sys
from pathlib import Path
from uuid import uuid4

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BACKEND = os.environ.get("ZANYRA_API_URL", "http://127.0.0.1:8041")
SUPABASE = settings.supabase_url.rstrip("/")
KEY = settings.supabase_publishable_key
CSV = ROOT / "sample_data" / "clinic_payments_demo.csv"
passed = 0


def check(condition, message):
    global passed
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    passed += 1
    print(f"ok  {message}")


def credentials(letter):
    email = os.environ.get(f"ZANYRA_{letter}_EMAIL") or input(f"Account {letter} e-mail: ").strip()
    password = os.environ.get(f"ZANYRA_{letter}_PASSWORD") or getpass.getpass(f"Account {letter} password (hidden): ")
    return email, password


def sign_in(http, letter):
    email, password = credentials(letter)
    response = http.post(
        f"{SUPABASE}/auth/v1/token", params={"grant_type": "password"},
        headers={"apikey": KEY}, json={"email": email, "password": password},
    )
    if response.status_code != 200:
        raise SystemExit(f"Account {letter} could not sign in ({response.status_code}): {response.json().get('msg') or response.text}")
    return response.json()["access_token"]


def main():
    if not (SUPABASE and KEY):
        raise SystemExit("Fill SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in backend/.env first.")

    with httpx.Client(timeout=120) as http:
        try:
            http.get(f"{BACKEND}/health").raise_for_status()
        except httpx.HTTPError:
            raise SystemExit(f"The backend is not running at {BACKEND}. Start it with .\\start-backend.ps1")

        token_a, token_b = sign_in(http, "A"), sign_in(http, "B")
        A = {"Authorization": f"Bearer {token_a}"}
        B = {"Authorization": f"Bearer {token_b}"}
        rest_b = {"apikey": KEY, "Authorization": f"Bearer {token_b}"}

        # ---- signed out -------------------------------------------------------
        check(http.get(f"{BACKEND}/app/projects").status_code == 401, "signed-out request to the backend is refused (401)")
        anon = http.get(f"{SUPABASE}/rest/v1/projects", headers={"apikey": KEY})
        check(anon.status_code in (401, 403) or anon.json() == [], "signed-out request straight to Supabase sees no projects")

        # ---- Demonstration A --------------------------------------------------
        me_a = http.get(f"{BACKEND}/app/me", headers=A).json()
        me_b = http.get(f"{BACKEND}/app/me", headers=B).json()
        check(me_a["id"] != me_b["id"], f"two different accounts signed in ({me_a['email']}, {me_b['email']})")

        project = http.post(f"{BACKEND}/app/projects", headers=A,
                            json={"name": "Fictional Clinic Payments", "description": "Week 10 live check"})
        check(project.status_code == 201, "A creates a project")
        project = project.json()
        check(project["owner_id"] == me_a["id"], "the project's owner is A (taken from the token)")
        check(any(p["id"] == project["id"] for p in http.get(f"{BACKEND}/app/projects", headers=A).json()),
              "the project comes back from the database")

        with CSV.open("rb") as handle:
            dataset = http.post(f"{BACKEND}/app/projects/{project['id']}/datasets", headers=A,
                                files={"file": (CSV.name, handle, "text/csv")})
        check(dataset.status_code == 201, f"A uploads {CSV.name} into the project ({dataset.status_code})")
        dataset = dataset.json()

        public = http.get(f"{SUPABASE}/storage/v1/object/public/datasets/{me_a['id']}/{project['id']}/{dataset['id']}.csv")
        check(public.status_code != 200, "the stored dataset has no public link (private bucket)")

        request_id = str(uuid4())
        body = {"project_id": project["id"], "dataset_id": dataset["id"], "request_id": request_id,
                "value_column": "amount_paid", "category_column": "service", "date_column": "visit_date",
                "currency": "NGN", "remove_duplicates": False}
        analysis = http.post(f"{BACKEND}/app/analyses", headers=A, json=body)
        check(analysis.status_code == 200 and analysis.json()["status"] == "completed",
              f"A runs a saved analysis ({analysis.status_code} {analysis.json().get('status', analysis.text)})")
        analysis = analysis.json()
        metrics = analysis["result"]["analytics"]["result"]["metrics"]
        check(metrics == {"record_count": 8, "total": 60000.0, "average_per_record": 7500.0},
              "saved results: 8 records, NGN 60,000 total, NGN 7,500 average")
        again = http.post(f"{BACKEND}/app/analyses", headers=A, json=body).json()
        check(again["id"] == analysis["id"] and again["reused"], "the same request_id twice gives ONE saved analysis")

        png = analysis["result"]["charts"]["bar"]["envelope"]["result"]["artifacts"][0]
        check(png["signed_url"] and http.get(png["signed_url"]).content.startswith(b"\x89PNG"),
              "the stored bar chart opens through its short-lived link")

        report = http.post(f"{BACKEND}/app/analyses/{analysis['id']}/reports", headers=A,
                           json={"use_ai": False, "request_id": str(uuid4())}).json()
        check(report["status"] == "ready", f"A saves a report ({report['status']} {report.get('error_message') or ''})")

        reopened = http.get(f"{BACKEND}/app/analyses/{analysis['id']}", headers=A).json()
        check(reopened["result"]["analytics"]["result"]["metrics"]["total"] == 60000.0
              and [r["id"] for r in reopened["reports"]] == [report["id"]],
              "A reopens the saved analysis with its report (no agent re-run)")

        link = http.get(f"{BACKEND}/app/reports/{report['id']}/download-link", headers=A).json()
        check(http.get(link["url"]).content.startswith(b"%PDF"), "A downloads the stored PDF through a fresh link")

        # ---- Demonstration B --------------------------------------------------
        check(all(p["id"] != project["id"] for p in http.get(f"{BACKEND}/app/projects", headers=B).json()),
              "B's project list does not include A's project")
        check(http.get(f"{BACKEND}/app/analyses/{analysis['id']}", headers=B).status_code == 404,
              "B opening A's analysis URL is refused (404)")
        check(http.get(f"{BACKEND}/app/reports/{report['id']}/download-link", headers=B).status_code == 404,
              "B asking for A's report download is refused (404)")
        check(http.post(f"{BACKEND}/app/analyses", headers=B, json={**body, "request_id": str(uuid4())}).status_code == 404,
              "B attaching an analysis to A's project is refused (404)")

        direct = http.get(f"{SUPABASE}/rest/v1/analyses", headers=rest_b, params={"id": f"eq.{analysis['id']}"})
        check(direct.status_code == 200 and direct.json() == [], "B asking Supabase directly for A's analysis gets nothing (RLS)")
        sneaky = http.post(f"{SUPABASE}/rest/v1/analyses", headers={**rest_b, "Prefer": "return=minimal"},
                           json={"project_id": project["id"], "dataset_id": dataset["id"],
                                 "request_id": str(uuid4()), "request_config": {}})
        check(sneaky.status_code in (401, 403), f"B inserting into A's project directly in Supabase is refused ({sneaky.status_code})")
        stolen = http.get(f"{SUPABASE}/storage/v1/object/authenticated/artifacts/"
                          f"{me_a['id']}/{project['id']}/{analysis['id']}/reports/{report['id']}.pdf", headers=rest_b)
        check(stolen.status_code != 200, f"B downloading A's PDF straight from storage is refused ({stolen.status_code})")

    print(f"\nALL {passed} LIVE CHECKS PASSED. (Test rows and files were left in Account A for you to inspect.)")


if __name__ == "__main__":
    main()
