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


def test_a_key_value_node_can_leave_without_dropping_the_call():
    snaps = trace(_by("aws-clave-valor"), ticks=16)
    gone = next(item for item in snaps if item["schedule"]["time_s"] == 1.6)
    back = next(item for item in snaps if item["schedule"]["time_s"] == 3.2)
    assert gone["nodes"]["c"]["arrival_rps"] == 0
    assert gone["global"]["error_rate"] == 0
    assert back["nodes"]["c"]["arrival_rps"] > 0


def test_the_aws_web_shape_stays_healthy():
    snap = run(_by("aws-web"), ticks=8)
    assert snap["global"]["error_rate"] < 0.02
    assert snap["global"]["bottleneck"] is None
    assert snap["nodes"]["db"]["arrival_rps"] < snap["nodes"]["api"]["arrival_rps"]
    assert {item.family for item in aws_architectures()} == {"aws"}
