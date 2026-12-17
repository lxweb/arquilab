from app.catalog import cola_sin_workers, incidents, lenta, pico
from app.catalog import apply_fix
from app.experiments import compare, ramp, settle, sweep, verdict
from app.iac import bundle
from app.schemas import Design, Objective, Workload
from tests.test_engine import chain, node, edge, run


def test_ramp_names_the_small_database_and_repeats():
    design = Design(
        workload=Workload(rps=5, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("api", "app", replicas=2, capacity_rps=400, latency_ms=10),
            node("db", "db", capacity_rps=40, latency_ms=8, write_capacity_factor=1),
        ],
        edges=[edge("e1", "users", "api"), edge("e2", "api", "db")],
    )
    first = ramp(design)
    second = ramp(design)
    assert first["break"]["bottleneck"] == "db"
    assert first["break"]["rps"] > 0
    assert first["last_healthy"] is not None
    assert first["break"]["rps"] > first["last_healthy"]["rps"]
    assert second["break"] == first["break"]


def test_sweep_hit_rate_lowers_error():
    design = Design(
        workload=Workload(rps=80, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("cache", "cache", hit_rate=0, capacity_rps=500, latency_ms=2),
            node("db", "db", capacity_rps=20, latency_ms=8, write_capacity_factor=1, max_queue=5),
        ],
        edges=[edge("e1", "users", "cache", writes=False), edge("e2", "cache", "db", writes=False)],
    )
    result = sweep(design, "hit_rate", 0, 0.95, 0.45, "cache")
    assert result["points"][0]["error_rate"] > result["points"][-1]["error_rate"]
    assert result["points"][0]["p95_ms"] > result["points"][-1]["p95_ms"]


def test_compare_names_the_replica_change():
    before = chain(workload={"rps": 120}, app={"capacity_rps": 40, "replicas": 1, "max_queue": 10})
    after = before.model_copy(deep=True)
    after.nodes[1].config.replicas = 4
    diff = compare(before, settle(before), after, settle(after))
    assert "api" in diff["inputs"]
    assert diff["after"]["error_rate"] < diff["before"]["error_rate"] or diff["after"]["p95_ms"] < diff["before"]["p95_ms"]


def test_objective_fails_when_the_cap_is_crossed():
    design = chain(workload={"rps": 20})
    design.objective = Objective(max_p95_ms=500, max_error=0.5)
    quiet = verdict(design, run(design, ticks=4))
    assert quiet["pass"] is True
    design.objective = Objective(max_p95_ms=1, max_error=0.5)
    loud = verdict(design, run(design, ticks=4))
    assert loud["pass"] is False
    assert "p95" in loud["reasons"]


def test_new_incidents_open_and_their_fix_changes_the_run():
    for builder in (lenta, pico, cola_sin_workers):
        broken = builder()
        fixed = apply_fix(broken)
        before = run(broken, ticks=8)
        after = run(fixed, ticks=8)
        assert before != after
    slugs = [item.slug for item in incidents()]
    assert slugs.index("lenta") < slugs.index("tormenta")
    assert slugs.index("cola-sin-workers") < slugs.index("tormenta")


def test_iac_zip_names_the_four_boxes():
    design = Design(
        nodes=[
            node("users", "traffic"),
            node("api", "app"),
            node("cache", "cache"),
            node("db", "db"),
            node("queue", "queue"),
            node("ext", "external"),
        ],
        edges=[
            edge("e1", "users", "api"),
            edge("e2", "api", "cache"),
            edge("e3", "api", "db"),
            edge("e4", "api", "queue"),
        ],
    )
    import io
    import zipfile

    archive = zipfile.ZipFile(io.BytesIO(bundle(design)))
    names = set(archive.namelist())
    assert names == {"terraform/main.tf", "aws/template.yaml", "azure/main.bicep"}
    body = archive.read("terraform/main.tf").decode()
    assert "aws_ecs_service" in body
    assert "google_redis_instance" in body
    assert "azurerm_postgresql_flexible_server" in body
    assert "aws_sqs_queue" in body
    assert "ext" not in body
    assert "capacity_rps=" in body
