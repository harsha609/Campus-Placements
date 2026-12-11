# Campus Placement Intelligence and Student Readiness Advisory System

A modular FastAPI application based on the supplied requirements report. It provides synthetic demo data, CSV/XLSX import, validated student dossiers, dashboard analytics, placement classification, advisory PRI scoring, role-skill gaps, intervention workflows, read-only assistant questions, audit logging and CSV export.

## Run

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
python seed_data.py
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## API documentation

Open http://127.0.0.1:8000/docs.

## Demo data

`seed_data.py` creates 60 clearly labeled synthetic student records. The application is intentionally designed so synthetic data is not presented as verified institutional evidence.

## Roles

The UI role selector sends `X-Role` headers. Supported values are `placement-officer`, `training-coordinator`, and `administrator`. This is a demo authorization boundary; connect it to institutional identity and SSO before production use.
