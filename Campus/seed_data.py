import sqlite3
import random
from app.db import init_db, get_db

random.seed(471)
init_db()
conn = get_db()

branches = ["CSE", "ISE", "ECE", "Mechanical", "Civil"]
skills = ["Python", "SQL", "Java", "DSA", "Communication", "Testing", "Data Analysis"]
roles = {
    "Software Engineering": [("Python", 4), ("DSA", 4), ("SQL", 3), ("Communication", 3)],
    "Data Analysis": [("Python", 4), ("SQL", 4), ("Data Analysis", 4), ("Communication", 3)],
    "Testing": [("Testing", 4), ("Java", 3), ("SQL", 3), ("Communication", 3)],
}

conn.execute("DELETE FROM interventions")
conn.execute("DELETE FROM skill_evidence")
conn.execute("DELETE FROM placement_outcomes")
conn.execute("DELETE FROM experiences")
conn.execute("DELETE FROM academic_records")
conn.execute("DELETE FROM students")
conn.execute("DELETE FROM role_catalog")

for i in range(1, 61):
    branch = random.choice(branches)
    cohort = random.choice(["2024", "2025", "2026"])
    reg = f"AU{cohort[-2:]}{i:04d}"
    sid = f"STU{i:04d}"
    name = f"Student {i:02d}"
    conn.execute(
        "INSERT INTO students(student_id, registration_id, name, branch, cohort, is_synthetic) VALUES (?, ?, ?, ?, ?, 1)",
        (sid, reg, name, branch, cohort),
    )
    cgpa = round(random.uniform(6.0, 9.8), 2)
    exam = round(random.uniform(55, 96), 1)
    conn.execute("INSERT INTO academic_records(student_id, cgpa, exam_score, recorded_at) VALUES (?, ?, ?, '2026-01-15')",
                 (sid, cgpa, exam))
    duration = random.choice([0, 1, 2, 3, 4, 6])
    conn.execute("INSERT INTO experiences(student_id, internship_type, duration, verified) VALUES (?, ?, ?, ?)",
                 (sid, "Internship" if duration else None, duration, random.choice([0, 1]) if duration else 0))
    for skill in random.sample(skills, random.randint(3, 6)):
        conn.execute("INSERT INTO skill_evidence(student_id, skill, proficiency, evidence_source) VALUES (?, ?, ?, 'synthetic demo')",
                     (sid, skill, random.randint(1, 5)))
    score = cgpa * 4 + exam * 0.15 + duration * 3 + random.uniform(-12, 12)
    placed = score >= 62
    conn.execute(
        "INSERT INTO placement_outcomes(student_id, status, salary, employer, outcome_date) VALUES (?, ?, ?, ?, ?)",
        (sid, "Placed" if placed else "Not placed",
         round(random.uniform(300000, 900000)) if placed else None,
         random.choice(["Demo Systems", "Analytics Labs", "Campus Tech"]) if placed else None,
         "2026-05-30"),
    )

for role, requirements in roles.items():
    for skill, level in requirements:
        conn.execute("INSERT INTO role_catalog(role_name, skill, required_level, effective_date) VALUES (?, ?, ?, '2026-01-01')",
                     (role, skill, level))

for i in (3, 8, 14, 22):
    conn.execute(
        "INSERT INTO interventions(student_id, recommendation, owner, target_date, status) "
        "VALUES (?, 'Schedule a mock interview and DSA workshop', 'Training Coordinator', '2026-12-20', 'Pending approval')",
        (f"STU{i:04d}",),
    )

conn.commit()
conn.close()
print("Seeded 60 clearly labeled synthetic student records.")
