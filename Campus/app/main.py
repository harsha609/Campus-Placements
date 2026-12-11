import csv
import io
import joblib
import pandas as pd
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Header, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.db import init_db, get_db
from app.analytics import readiness_index, dashboard_metrics, train_model

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "models" / "placement_model.joblib"
MODEL_PATH.parent.mkdir(exist_ok=True)

init_db()
app = FastAPI(title="Campus Placement Intelligence")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


class InterventionCreate(BaseModel):
    student_id: str
    recommendation: str
    owner: str | None = None
    target_date: str | None = None


class RoleCreate(BaseModel):
    role_name: str
    skill: str
    required_level: int
    effective_date: str | None = None


def log_audit(action, actor, details):
    conn = get_db()
    conn.execute(
        "INSERT INTO audit_logs(action, actor, details, created_at) VALUES (?, ?, ?, ?)",
        (action, actor or "placement-officer", details, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    conn.close()


def require_role(role, allowed):
    if role not in allowed:
        raise HTTPException(status_code=403, detail="This role cannot access this action")


@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "templates" / "index.html").read_text(encoding="utf-8")


@app.get("/api/dashboard")
def dashboard():
    conn = get_db()
    metrics = dashboard_metrics(conn)
    conn.close()
    return metrics


@app.get("/api/students")
def search_students(q: str = "", x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "training-coordinator", "administrator", "student"})
    conn = get_db()
    if q:
        rows = conn.execute(
            "SELECT * FROM students WHERE registration_id LIKE ? OR name LIKE ? ORDER BY name LIMIT 50",
            (f"{q}%", f"%{q}%"),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM students ORDER BY name LIMIT 100").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/students/{student_id}")
def student_profile(student_id: str, x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "training-coordinator", "administrator", "student"})
    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE student_id=? OR registration_id=?", (student_id, student_id)).fetchone()
    if not student:
        conn.close()
        raise HTTPException(404, "Student not found")
    sid = student["student_id"]
    academic = conn.execute("SELECT * FROM academic_records WHERE student_id=? ORDER BY id DESC", (sid,)).fetchall()
    experience = conn.execute("SELECT * FROM experiences WHERE student_id=? ORDER BY id DESC", (sid,)).fetchall()
    skills = conn.execute("SELECT * FROM skill_evidence WHERE student_id=?", (sid,)).fetchall()
    outcomes = conn.execute("SELECT * FROM placement_outcomes WHERE student_id=?", (sid,)).fetchall()
    interventions = conn.execute("SELECT * FROM interventions WHERE student_id=? ORDER BY id DESC", (sid,)).fetchall()
    profile = dict(student)
    profile.update({
        "academics": [dict(r) for r in academic],
        "experiences": [dict(r) for r in experience],
        "skills": [dict(r) for r in skills],
        "outcomes": [dict(r) for r in outcomes],
        "interventions": [dict(r) for r in interventions],
        "readiness": readiness_index(conn, sid),
    })
    conn.close()
    log_audit("profile_view", x_role, f"Viewed student {sid}")
    return profile


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "administrator"})
    if not file.filename.lower().endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(400, "Only CSV or XLSX files are supported")
    content = await file.read()
    try:
        if file.filename.lower().endswith(".csv"):
            frame = pd.read_csv(io.BytesIO(content))
        else:
            frame = pd.read_excel(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(400, f"Could not parse file: {exc}")

    aliases = {c.lower().strip().replace(" ", "_"): c for c in frame.columns}
    required = {"registration_id", "name", "branch", "cohort"}
    missing = [name for name in required if name not in aliases]
    if missing:
        raise HTTPException(400, f"Missing required columns: {', '.join(missing)}")

    accepted = rejected = 0
    conn = get_db()
    for _, row in frame.iterrows():
        get = lambda key: row[aliases[key]] if key in aliases else None
        reg = str(get("registration_id")).strip() if pd.notna(get("registration_id")) else ""
        name = str(get("name")).strip() if pd.notna(get("name")) else ""
        branch = str(get("branch")).strip() if pd.notna(get("branch")) else ""
        cohort = str(get("cohort")).strip() if pd.notna(get("cohort")) else ""
        if not reg or not name or not branch or not cohort:
            rejected += 1
            continue
        student_id = reg
        try:
            conn.execute(
                "INSERT OR IGNORE INTO students(student_id, registration_id, name, branch, cohort, is_synthetic) "
                "VALUES (?, ?, ?, ?, ?, 1)",
                (student_id, reg, name, branch, cohort),
            )
            cgpa = get("cgpa")
            exam = get("exam_score")
            if pd.notna(cgpa) or pd.notna(exam):
                conn.execute(
                    "INSERT INTO academic_records(student_id, cgpa, exam_score, recorded_at) VALUES (?, ?, ?, ?)",
                    (student_id, float(cgpa) if pd.notna(cgpa) else None,
                     float(exam) if pd.notna(exam) else None, datetime.now().isoformat()),
                )
            internship = get("internship_type")
            duration = get("internship_duration")
            if pd.notna(internship) or pd.notna(duration):
                conn.execute(
                    "INSERT INTO experiences(student_id, internship_type, duration, verified) VALUES (?, ?, ?, 0)",
                    (student_id, str(internship) if pd.notna(internship) else None,
                     int(duration) if pd.notna(duration) else None),
                )
            status = get("placement_status")
            if pd.notna(status):
                salary = get("salary")
                conn.execute(
                    "INSERT INTO placement_outcomes(student_id, status, salary, employer, outcome_date) VALUES (?, ?, ?, ?, ?)",
                    (student_id, str(status).strip(), float(salary) if pd.notna(salary) else None,
                     str(get("employer")) if pd.notna(get("employer")) else None, datetime.now().date().isoformat()),
                )
            accepted += 1
        except Exception:
            rejected += 1
    conn.execute(
        "INSERT INTO imports(source_filename, uploaded_at, import_version, row_count, accepted_rows, rejected_rows) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (file.filename, datetime.now().isoformat(), "v1", len(frame), accepted, rejected),
    )
    conn.commit()
    conn.close()
    log_audit("import", x_role, f"{file.filename}: {accepted} accepted, {rejected} rejected")
    return {"filename": file.filename, "row_count": len(frame), "accepted": accepted, "rejected": rejected}


@app.post("/api/model/train")
def train(x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "administrator"})
    conn = get_db()
    model = train_model(conn)
    conn.close()
    if model is None:
        raise HTTPException(400, "At least 12 outcome records and both placement classes are needed")
    joblib.dump(model, MODEL_PATH)
    log_audit("model_train", x_role, "Placement classifier trained")
    return {"status": "trained", "model_version": "logistic-v1"}


@app.get("/api/students/{student_id}/prediction")
def predict(student_id: str, x_role: str = Header("placement-officer")):
    if not MODEL_PATH.exists():
        return {"available": False, "reason": "Model has not been trained"}
    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE student_id=? OR registration_id=?", (student_id, student_id)).fetchone()
    if not student:
        conn.close()
        raise HTTPException(404, "Student not found")
    sid = student["student_id"]
    academic = conn.execute("SELECT cgpa, exam_score FROM academic_records WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    exp = conn.execute("SELECT duration FROM experiences WHERE student_id=? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    conn.close()
    frame = pd.DataFrame([{
        "branch": student["branch"], "cohort": student["cohort"],
        "cgpa": academic["cgpa"] if academic else None,
        "exam_score": academic["exam_score"] if academic else None,
        "duration": exp["duration"] if exp and exp["duration"] is not None else 0,
    }])
    model = joblib.load(MODEL_PATH)
    probability = float(model.predict_proba(frame)[0][1])
    return {
        "available": True,
        "probability": round(probability, 4),
        "model_version": "logistic-v1",
        "caveat": "Association-based estimate, not a hiring decision or guarantee.",
    }


@app.get("/api/roles")
def roles():
    conn = get_db()
    rows = conn.execute("SELECT * FROM role_catalog ORDER BY role_name, skill").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/roles")
def add_role(payload: RoleCreate, x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "administrator"})
    if not 1 <= payload.required_level <= 5:
        raise HTTPException(400, "Required level must be from 1 to 5")
    conn = get_db()
    conn.execute(
        "INSERT INTO role_catalog(role_name, skill, required_level, effective_date) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(role_name, skill) DO UPDATE SET required_level=excluded.required_level, effective_date=excluded.effective_date",
        (payload.role_name, payload.skill, payload.required_level, payload.effective_date),
    )
    conn.commit()
    conn.close()
    return {"status": "saved"}


@app.get("/api/students/{student_id}/gaps")
def skill_gaps(student_id: str, role: str = Query(...), x_role: str = Header("placement-officer")):
    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE student_id=? OR registration_id=?", (student_id, student_id)).fetchone()
    if not student:
        conn.close()
        raise HTTPException(404, "Student not found")
    sid = student["student_id"]
    requirements = conn.execute("SELECT skill, required_level FROM role_catalog WHERE role_name=?", (role,)).fetchall()
    skills = {r["skill"].lower(): r["proficiency"] or 0 for r in
              conn.execute("SELECT skill, proficiency FROM skill_evidence WHERE student_id=?", (sid,)).fetchall()}
    gaps = [{"skill": r["skill"], "required": r["required_level"],
             "recorded": skills.get(r["skill"].lower()), "gap": max(0, r["required_level"] - (skills.get(r["skill"].lower()) or 0))}
            for r in requirements]
    conn.close()
    return {"role": role, "gaps": gaps}


@app.post("/api/interventions")
def create_intervention(payload: InterventionCreate, x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "administrator", "training-coordinator"})
    conn = get_db()
    exists = conn.execute("SELECT 1 FROM students WHERE student_id=?", (payload.student_id,)).fetchone()
    if not exists:
        conn.close()
        raise HTTPException(404, "Student not found")
    conn.execute(
        "INSERT INTO interventions(student_id, recommendation, owner, target_date, status) VALUES (?, ?, ?, ?, 'Pending approval')",
        (payload.student_id, payload.recommendation, payload.owner, payload.target_date),
    )
    conn.commit()
    conn.close()
    log_audit("intervention_created", x_role, f"Recommendation for {payload.student_id}")
    return {"status": "pending approval"}


@app.get("/api/exports/csv")
def export_csv(branch: str = "", cohort: str = "", x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "administrator"})
    conn = get_db()
    query = "SELECT s.*, p.status, p.salary, p.employer FROM students s LEFT JOIN placement_outcomes p ON p.student_id=s.student_id WHERE 1=1"
    params = []
    if branch:
        query += " AND s.branch=?"; params.append(branch)
    if cohort:
        query += " AND s.cohort=?"; params.append(cohort)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows([dict(r) for r in rows])
    log_audit("export_csv", x_role, f"branch={branch or 'all'}, cohort={cohort or 'all'}")
    output.seek(0)
    return StreamingResponse(io.BytesIO(output.getvalue().encode("utf-8")), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=placement_report.csv"})


@app.get("/api/exports/pdf")
def export_pdf(branch: str = "", cohort: str = "", x_role: str = Header("placement-officer")):
    require_role(x_role, {"placement-officer", "administrator"})
    conn = get_db()
    metrics = dashboard_metrics(conn)
    conn.close()
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle("Campus Placement Report")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(50, 800, "Campus Placement Report")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(50, 782, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    pdf.drawString(50, 766, f"Filters: branch={branch or 'All'}; cohort={cohort or 'All'}")
    pdf.drawString(50, 742, f"Students: {metrics['total_students']}  |  Placed: {metrics['placed']}  |  Rate: {metrics['placement_rate']}%")
    pdf.setStrokeColorRGB(0.85, 0.87, 0.90)
    pdf.line(50, 728, 545, 728)
    y = 704
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, y, "Branch summary")
    y -= 22
    pdf.setFont("Helvetica", 10)
    for item in metrics["branches"]:
        pdf.drawString(50, y, f"{item['branch']}: {item['placed']} placed / {item['total']} students ({item['rate']}%)")
        y -= 18
    y -= 16
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, y, "Data caveat")
    y -= 20
    pdf.setFont("Helvetica", 9)
    pdf.drawString(50, y, "Synthetic demonstration data is not verified institutional student evidence.")
    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    log_audit("export_pdf", x_role, f"branch={branch or 'all'}, cohort={cohort or 'all'}")
    return StreamingResponse(buffer, media_type="application/pdf",
                             headers={"Content-Disposition": "attachment; filename=placement_report.pdf"})


@app.post("/api/ask")
def ask(payload: dict):
    question = str(payload.get("question", "")).lower()
    blocked = any(word in question for word in ("delete ", "drop ", "update ", "insert ", "alter ", "truncate "))
    if blocked:
        return {"answer": "This request was rejected because destructive SQL actions are not allowed.", "citations": []}
    conn = get_db()
    if "branch" in question:
        metrics = dashboard_metrics(conn)
        answer = f"There are {metrics['total_students']} students in the cohort. " + " ".join(
            f"{b['branch']} has {b['placed']} placements out of {b['total']}." for b in metrics["branches"]
        )
    else:
        metrics = dashboard_metrics(conn)
        answer = f"The approved cohort contains {metrics['total_students']} students and {metrics['placed']} placed students ({metrics['placement_rate']}%)."
    conn.close()
    return {"answer": answer, "citations": ["Dashboard aggregate query", "Stored placement_outcomes table"]}
