from fastapi.testclient import TestClient

from app.catalog import web_cache
from app.main import app


def test_health_templates_and_saved_design(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "arquilab.db"))
    design = web_cache().model_dump(mode="json")
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        templates = client.get("/api/templates")
        assert templates.status_code == 200
        assert any(item["slug"] == "web-cache" for item in templates.json())
        created = client.post("/api/designs", json=design)
        assert created.status_code == 200
        design_id = created.json()["id"]
        listed = client.get("/api/designs")
        assert any(item["id"] == design_id for item in listed.json())
        step_response = client.post("/api/simulate/step", json={"design": design, "state": {}, "dt": 0.2})
        assert step_response.status_code == 200
        assert "bottleneck" in step_response.json()["global"]
        assert client.delete(f"/api/designs/{design_id}").status_code == 204
        english = client.get("/api/templates", headers={"Accept-Language": "en"})
        web = next(item for item in english.json() if item["slug"] == "web-cache")
        assert web["name"] == "Web with cache"
        assert web["nodes"][0]["name"] == "Users"
        spanish = client.get("/api/catalog")
        assert spanish.json()[0]["label"] == "Usuarios"
