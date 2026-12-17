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


def test_home_study_path_projects_and_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "arquilab.db"))
    design = web_cache().model_dump(mode="json")
    with TestClient(app) as client:
        home = client.get("/api/home").json()
        assert [item["slug"] for item in home["study"]] == [
            "cache-frio",
            "replica-caida",
            "lenta",
            "pico",
            "cola-sin-workers",
            "tormenta",
        ]
        assert all(item["status"] == "new" for item in home["study"])
        assert home["resume"] is None
        assert home["projects"] == []

        opened = client.post("/api/open", json={"kind": "study", "ref": "cache-frio"})
        assert opened.status_code == 200
        body = opened.json()
        assert body["study"][0]["status"] == "started"
        assert body["resume"]["kind"] == "study"
        assert body["resume"]["name"] == "Incidente: caché fría"

        resolved = client.post("/api/study/cache-frio/resolve")
        assert resolved.json()["study"][0]["status"] == "resolved"
        again = client.post("/api/open", json={"kind": "study", "ref": "cache-frio"})
        assert again.json()["study"][0]["status"] == "resolved"

        assert client.post("/api/open", json={"kind": "study", "ref": "no-existe"}).status_code == 404
        assert client.post("/api/study/no-existe/resolve").status_code == 404

        created = client.post("/api/designs", json=design).json()
        listed = client.post("/api/open", json={"kind": "project", "ref": created["id"]}).json()
        assert listed["resume"]["ref"] == created["id"]
        run = client.put(
            f"/api/designs/{created['id']}/run",
            json={"bottleneck": "Postgres", "error_rate": 0.4, "p95_ms": 900},
        )
        assert run.status_code == 200
        project = next(item for item in client.get("/api/home").json()["projects"] if item["id"] == created["id"])
        assert project["run"]["bottleneck"] == "Postgres"

        english = client.get("/api/home", headers={"Accept-Language": "en"})
        assert english.json()["study"][0]["name"] == "Incident: cold cache"

        assert client.delete(f"/api/designs/{created['id']}").status_code == 204
        after = client.get("/api/home").json()
        assert after["projects"] == []
        assert after["resume"] is None
