import os

from fastapi.testclient import TestClient
from main import app


def test_synthetic_score(monkeypatch):
    monkeypatch.setenv("DATABASE_URL",os.environ["TEST_SCORER_DATABASE_URL"])
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        body = dict(job="Python SQL",skills="Python",summary="Python",experience="Python")
        assert client.post("/api/score",json=body).json()==dict(score=50,found=["python"],missing=["sql"])
