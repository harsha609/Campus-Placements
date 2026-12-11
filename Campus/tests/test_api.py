import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_dashboard_is_available():
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    assert "total_students" in response.json()


def test_unknown_student_has_clear_result():
    response = client.get("/api/students/NOT-A-STUDENT")
    assert response.status_code == 404


def test_destructive_assistant_request_is_rejected():
    response = client.post("/api/ask", json={"question": "Drop the students table"})
    assert response.status_code == 200
    assert "rejected" in response.json()["answer"].lower()
