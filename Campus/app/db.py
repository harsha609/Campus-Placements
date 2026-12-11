import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "placement.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT UNIQUE NOT NULL,
            registration_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            branch TEXT NOT NULL,
            cohort TEXT NOT NULL,
            is_synthetic INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS academic_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            cgpa REAL,
            exam_score REAL,
            recorded_at TEXT,
            FOREIGN KEY(student_id) REFERENCES students(student_id)
        );

        CREATE TABLE IF NOT EXISTS experiences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            internship_type TEXT,
            duration INTEGER,
            verified INTEGER DEFAULT 0,
            FOREIGN KEY(student_id) REFERENCES students(student_id)
        );

        CREATE TABLE IF NOT EXISTS skill_evidence (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            skill TEXT NOT NULL,
            proficiency INTEGER,
            evidence_source TEXT,
            FOREIGN KEY(student_id) REFERENCES students(student_id)
        );

        CREATE TABLE IF NOT EXISTS placement_outcomes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            status TEXT NOT NULL,
            salary REAL,
            employer TEXT,
            outcome_date TEXT,
            FOREIGN KEY(student_id) REFERENCES students(student_id)
        );

        CREATE TABLE IF NOT EXISTS role_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role_name TEXT NOT NULL,
            skill TEXT NOT NULL,
            required_level INTEGER NOT NULL,
            effective_date TEXT,
            UNIQUE(role_name, skill)
        );

        CREATE TABLE IF NOT EXISTS interventions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            recommendation TEXT NOT NULL,
            owner TEXT,
            target_date TEXT,
            status TEXT NOT NULL DEFAULT 'Pending approval',
            outcome TEXT,
            FOREIGN KEY(student_id) REFERENCES students(student_id)
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            actor TEXT,
            details TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_filename TEXT NOT NULL,
            uploaded_at TEXT NOT NULL,
            import_version TEXT NOT NULL,
            row_count INTEGER NOT NULL,
            accepted_rows INTEGER NOT NULL,
            rejected_rows INTEGER NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()
