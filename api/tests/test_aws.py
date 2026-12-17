import pytest

from app.catalog import aws_architectures
from tests.test_engine import run, trace


def _by(slug: str):
    return next(item for item in aws_architectures() if item.slug == slug)


def test_aws_door_sheds_the_excess_and_the_service_keeps_working():
    snap = run(_by("aws-descarte"), ticks=8)
    assert snap["nodes"]["gw"]["error_rate"] == 0.5
    assert snap["nodes"]["api"]["arrival_rps"] == 80
    assert snap["nodes"]["api"]["error_rate"] == 0


def test_retry_budget_holds_the_provider_below_an_open_retry():
    capped = run(_by("aws-reintento"), ticks=10)
    loose = _by("aws-reintento").model_copy(deep=True)
    loose.edges[1].retry_budget_rps = 0
    opened = run(loose, ticks=10)
    assert capped["edges"]["e2"]["amplification"] < opened["edges"]["e2"]["amplification"]
    assert capped["nodes"]["ext"]["arrival_rps"] < opened["nodes"]["ext"]["arrival_rps"]
    assert capped["global"]["p95_ms"] < 200


def test_the_worker_drains_and_the_client_does_not_wait():
    snap = run(_by("aws-cola"), ticks=8)
    assert snap["global"]["error_rate"] == 0
    assert snap["global"]["bottleneck"] is None
    assert snap["nodes"]["users"]["p50_ms"] < snap["nodes"]["worker"]["p50_ms"]
    assert snap["nodes"]["queue"]["queue"] < 1


def test_one_replica_drops_and_the_rest_absorb_it():
    snaps = trace(_by("aws-estabilidad"), ticks=16)
    quiet = next(item for item in snaps if item["schedule"]["time_s"] == 0.6)
    broken = next(item for item in snaps if item["schedule"]["time_s"] == 1.6)
    assert quiet["nodes"]["api"]["utilization"] < broken["nodes"]["api"]["utilization"] < 0.5
    assert broken["global"]["error_rate"] == 0
    assert broken["global"]["bottleneck"] is None


def test_dynamodb_serves_at_the_provisioned_read_capacity():
    snap = run(_by("aws-clave-valor"), ticks=8)
    assert snap["nodes"]["table"]["arrival_rps"] == 60
    assert snap["nodes"]["table"]["error_rate"] == 0
    tight = _by("aws-clave-valor").model_copy(deep=True)
    next(node for node in tight.nodes if node.id == "table").service_config["rcu"] = 20
    choked = run(tight, ticks=8)
    assert choked["nodes"]["table"]["error_rate"] > 0.2


def test_the_box_uses_the_service_size_not_a_generic_capacity():
    from app.aws_services import apply_node
    from app.schemas import DesignNode

    ec2 = DesignNode(id="a", type="app", name="EC2", service="ec2", service_config={"instance_type": "t4g.micro", "count": 2, "duration_ms": 15})
    apply_node(ec2)
    assert ec2.config.capacity_rps == 20
    assert ec2.config.replicas == 2
    assert ec2.config.latency_ms == 15

    fn = DesignNode(id="b", type="app", name="Lambda", service="lambda", service_config={"memory_mb": 128, "duration_ms": 100, "timeout_s": 30, "concurrency": 4})
    apply_node(fn)
    assert fn.config.latency_ms == pytest.approx(100 * 1769 / 128)
    assert fn.config.capacity_rps == pytest.approx(min(10, 1000 / fn.config.latency_ms))
    assert fn.config.replicas == 4

    task = DesignNode(id="c", type="app", name="Fargate", service="fargate", service_config={"vcpu": 1, "memory_gb": 99, "desired": 3, "duration_ms": 28})
    apply_node(task)
    assert task.config.capacity_rps == 100
    assert task.config.replicas == 3

    fifo = DesignNode(id="d", type="queue", name="SQS", service="sqs", service_config={"queue_type": "fifo"})
    apply_node(fifo)
    assert fifo.config.capacity_rps == 3000
    assert fifo.config.max_queue == 120000


def test_the_aws_web_shape_stays_healthy():
    snap = run(_by("aws-web"), ticks=8)
    assert snap["global"]["error_rate"] < 0.02
    assert snap["global"]["bottleneck"] is None
    assert snap["nodes"]["db"]["arrival_rps"] < snap["nodes"]["api"]["arrival_rps"]
    assert {item.family for item in aws_architectures()} == {"aws"}
