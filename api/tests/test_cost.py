from app.cost import estimate
from app.schemas import Design, Workload
from tests.test_engine import node, edge


def _design() -> Design:
    return Design(
        name="costo",
        workload=Workload(rps=40, read_ratio=0.9),
        nodes=[
            node("users", "traffic"),
            node("api", "app", replicas=2, capacity_rps=90),
            node("db", "db", capacity_rps=100),
            node("cache", "cache", replicas=1),
            node("queue", "queue"),
            node("ext", "external"),
        ],
        edges=[
            edge("e1", "users", "api"),
            edge("e2", "api", "db"),
            edge("e3", "api", "cache"),
            edge("e4", "api", "queue"),
        ],
    )


def test_monthly_cost_is_stable_and_names_three_regions():
    first = estimate(_design())
    second = estimate(_design())
    assert first == second
    assert [cloud["id"] for cloud in first["clouds"]] == ["aws", "google", "azure"]
    assert [cloud["region"] for cloud in first["clouds"]] == ["us-east-1", "us-central1", "eastus"]
    assert all(cloud["total_usd"] > 0 for cloud in first["clouds"])
    aws_api = next(line for line in first["clouds"][0]["lines"] if line["name"] == "api")
    assert aws_api["usd"] == 72.08
    assert "Fargate" in aws_api["sku"]


def test_more_replicas_raise_only_the_service_line():
    design = _design()
    before = estimate(design)
    design.nodes[1].config.replicas = 4
    after = estimate(design)
    before_api = next(line["usd"] for line in before["clouds"][0]["lines"] if line["name"] == "api")
    after_api = next(line["usd"] for line in after["clouds"][0]["lines"] if line["name"] == "api")
    before_db = next(line["usd"] for line in before["clouds"][0]["lines"] if line["name"] == "db")
    after_db = next(line["usd"] for line in after["clouds"][0]["lines"] if line["name"] == "db")
    assert after_api == round(before_api * 2, 2)
    assert after_db == before_db


def test_users_and_external_are_not_billed_and_cdn_is_named():
    design = Design(
        workload=Workload(rps=10, read_ratio=1),
        nodes=[node("users", "traffic"), node("cdn", "cdn"), node("ext", "external"), node("index", "index")],
        edges=[],
    )
    result = estimate(design)
    for cloud in result["clouds"]:
        assert cloud["total_usd"] == 0
        assert cloud["lines"] == []
        assert cloud["omitted"] == ["cdn", "index"]


def test_a_quiet_queue_stays_inside_the_free_request_band():
    design = Design(
        workload=Workload(rps=0.05, read_ratio=1),
        nodes=[node("users", "traffic"), node("queue", "queue")],
        edges=[edge("e1", "users", "queue")],
    )
    aws = estimate(design)["clouds"][0]
    queue = next(line for line in aws["lines"] if line["name"] == "Cola")
    assert queue["usd"] == 0
