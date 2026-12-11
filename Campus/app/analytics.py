import sqlite3
import math
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
from sklearn.calibration import CalibratedClassifierCV


def readiness_index(conn, student_id):
    student = conn.execute("SELECT * FROM students WHERE student_id=?", (student_id,)).fetchone()
    academic = conn.execute("SELECT cgpa, exam_score FROM academic_records WHERE student_id=? ORDER BY id DESC LIMIT 1", (student_id,)).fetchone()
    exp = conn.execute("SELECT duration, verified FROM experiences WHERE student_id=? ORDER BY id DESC LIMIT 1", (student_id,)).fetchone()
    skills = conn.execute("SELECT proficiency FROM skill_evidence WHERE student_id=?", (student_id,)).fetchall()
    if not student:
        return None

    parts = {}
    cgpa = academic["cgpa"] if academic else None
    exam = academic["exam_score"] if academic else None
    if cgpa is not None:
        parts["Academics"] = round(max(0, min(100, cgpa * 10)), 1)
    else:
        parts["Academics"] = None
    if exam is not None:
        parts["Assessment"] = round(max(0, min(100, exam)), 1)
    else:
        parts["Assessment"] = None
    if exp and exp["duration"] is not None:
        parts["Internship"] = round(min(100, exp["duration"] * 20 * (1.0 if exp["verified"] else 0.7)), 1)
    else:
        parts["Internship"] = None
    if skills:
        parts["Skills"] = round(sum(s["proficiency"] or 0 for s in skills) / len(skills) / 5 * 100, 1)
    else:
        parts["Skills"] = None

    weights = {"Academics": 0.35, "Assessment": 0.25, "Internship": 0.20, "Skills": 0.20}
    available_weight = sum(weights[k] for k, v in parts.items() if v is not None)
    if available_weight:
        score = sum((parts[k] or 0) * weights[k] for k in parts) / available_weight
    else:
        score = 0
    return {"score": round(score, 1), "components": parts, "missing": [k for k, v in parts.items() if v is None]}


def dashboard_metrics(conn):
    total = conn.execute("SELECT COUNT(*) AS n FROM students").fetchone()["n"]
    placed = conn.execute(
        "SELECT COUNT(DISTINCT student_id) AS n FROM placement_outcomes WHERE lower(status)='placed'"
    ).fetchone()["n"]
    internship_count = conn.execute(
        "SELECT COUNT(DISTINCT student_id) AS n FROM experiences"
    ).fetchone()["n"]
    skill_count = conn.execute(
        "SELECT COUNT(DISTINCT student_id) AS n FROM skill_evidence"
    ).fetchone()["n"]
    branch_rows = conn.execute(
        "SELECT s.branch, COUNT(*) AS total, SUM(CASE WHEN lower(p.status)='placed' THEN 1 ELSE 0 END) AS placed "
        "FROM students s LEFT JOIN placement_outcomes p ON p.student_id=s.student_id GROUP BY s.branch"
    ).fetchall()
    branches = [{"branch": r["branch"], "total": r["total"], "placed": r["placed"] or 0,
                 "rate": round((r["placed"] or 0) / r["total"] * 100, 1)} for r in branch_rows]
    return {
        "total_students": total,
        "placed": placed,
        "placement_rate": round(placed / total * 100, 1) if total else 0,
        "branch_count": len(branches),
        "internship_coverage": round(internship_count / total * 100, 1) if total else 0,
        "skill_coverage": round(skill_count / total * 100, 1) if total else 0,
        "branches": branches,
    }


def train_model(conn):
    rows = conn.execute(
        """
        SELECT s.student_id, s.branch, s.cohort, a.cgpa, a.exam_score,
               COALESCE(e.duration, 0) AS duration,
               CASE WHEN lower(p.status)='placed' THEN 1 ELSE 0 END AS placed
        FROM students s
        LEFT JOIN academic_records a ON a.student_id=s.student_id
        LEFT JOIN experiences e ON e.student_id=s.student_id
        LEFT JOIN placement_outcomes p ON p.student_id=s.student_id
        """
    ).fetchall()
    if len(rows) < 12:
        return None

    data = [dict(r) for r in rows]
    X = [{k: r[k] for k in ("branch", "cohort", "cgpa", "exam_score", "duration")} for r in data]
    y = np.array([r["placed"] for r in data])
    if len(set(y)) < 2:
        return None

    import pandas as pd
    frame = pd.DataFrame(X)
    cat = ["branch", "cohort"]
    num = ["cgpa", "exam_score", "duration"]
    pre = ColumnTransformer([
        ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")), ("onehot", OneHotEncoder(handle_unknown="ignore"))]), cat),
        ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), num),
    ])
    base = LogisticRegression(max_iter=1000, class_weight="balanced")
    model = CalibratedClassifierCV(base, method="sigmoid", cv=min(3, len(frame)))
    try:
        pipe = Pipeline([("pre", pre), ("model", model)])
        pipe.fit(frame, y)
        return pipe
    except Exception:
        return None
