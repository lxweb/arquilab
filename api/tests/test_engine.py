import pytest

from app.catalog import apply_fix, cache_frio, incidents, replica_caida, templates, tormenta, web_cache
from app.engine import step
from app.schemas import Design, DesignEdge, DesignNode, FaultModel, NodeConfig, Schedule, Workload


def run(design: Design, ticks: int = 12, dt: float = 0.2):
    state: dict = {}
    snap = None
    for _ in range(ticks):
        snap = step(design, state, dt)
        state = snap["state"]
    return snap


def trace(design: Design, ticks: int = 6, dt: float = 0.2):
    state: dict = {}
    snaps = []
    for _ in range(ticks):
        snap = step(design, state, dt)
        state = snap["state"]
        snaps.append(snap)
    return snaps


def node(node_id, kind, **cfg) -> DesignNode:
    fault = cfg.pop("fault", None)
    return DesignNode(
        id=node_id,
        type=kind,
        name=node_id,
        config=NodeConfig(**cfg),
        fault=FaultModel(**fault) if fault else FaultModel(),
    )


def edge(edge_id, source, target, **kw) -> DesignEdge:
    return DesignEdge(id=edge_id, source=source, target=target, **kw)


def chain(**kw) -> Design:
    app = {"replicas": 1, "capacity_rps": 200, "latency_ms": 30, "max_queue": 50, **kw.pop("app", {})}
    workload = kw.pop("workload", {})
    edges = kw.pop("edges", None)
    extra_nodes = kw.pop("nodes", [])
    return Design(
        name="t",
        workload=Workload(**({"rps": 50, "read_ratio": 1} | workload)),
        nodes=[
            node("users", "traffic", latency_ms=0, capacity_rps=1_000_000),
            node("api", "app", **app),
            *extra_nodes,
        ],
        edges=edges or [edge("e1", "users", "api")],
    )


def test_under_capacity_matches_configured_latency():
    snap = run(chain(), ticks=6)
    assert snap["nodes"]["api"]["utilization"] == pytest.approx(0.25, abs=0.02)
    assert snap["nodes"]["api"]["error_rate"] == pytest.approx(0, abs=0.01)
    assert snap["global"]["p50_ms"] == pytest.approx(30, abs=1)
    assert snap["global"]["error_rate"] < 0.02


def test_over_capacity_drops_requests():
    design = chain(workload={"rps": 500}, app={"capacity_rps": 100, "max_queue": 10})
    snap = run(design, ticks=20)
    assert snap["nodes"]["api"]["utilization"] > 2
    assert snap["nodes"]["api"]["error_rate"] == pytest.approx(0.8, abs=0.08)
    assert snap["global"]["error_rate"] > 0.5


def test_cache_absorbs_reads():
    design = Design(
        name="cache",
        workload=Workload(rps=100, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("cache", "cache", hit_rate=0.9, capacity_rps=5000, latency_ms=2),
            node("db", "db", capacity_rps=1000, latency_ms=200),
        ],
        edges=[edge("e1", "users", "cache", writes=False), edge("e2", "cache", "db", writes=False)],
    )
    snap = run(design, ticks=4)
    assert snap["nodes"]["cache"]["arrival_rps"] == pytest.approx(100, abs=1)
    assert snap["nodes"]["db"]["arrival_rps"] == pytest.approx(10, abs=1)
    assert snap["global"]["p50_ms"] < 30


def test_cache_miss_includes_database_latency():
    design = Design(
        name="miss",
        workload=Workload(rps=20, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("cache", "cache", hit_rate=0, capacity_rps=5000, latency_ms=2),
            node("db", "db", capacity_rps=1000, latency_ms=200),
        ],
        edges=[edge("e1", "users", "cache", writes=False), edge("e2", "cache", "db", writes=False)],
    )
    snap = run(design, ticks=4)
    assert snap["global"]["p50_ms"] > 180


def test_writes_bypass_read_cache():
    design = Design(
        name="writes",
        workload=Workload(rps=80, read_ratio=0),
        nodes=[
            node("users", "traffic"),
            node("api", "app", replicas=1, capacity_rps=500, latency_ms=5, max_queue=20),
            node("cache", "cache", hit_rate=0.9, capacity_rps=5000, latency_ms=2),
            node("db", "db", capacity_rps=500, latency_ms=8, write_capacity_factor=1, write_latency_ms=8),
        ],
        edges=[
            edge("e1", "users", "api"),
            edge("e2", "api", "cache", writes=False),
            edge("e3", "cache", "db", writes=False),
            edge("e4", "api", "db", reads=False),
        ],
    )
    snap = run(design, ticks=4)
    assert snap["nodes"]["cache"]["arrival_rps"] == pytest.approx(0, abs=0.1)
    assert snap["nodes"]["db"]["arrival_rps"] == pytest.approx(80, abs=1)


def test_replicas_scale_capacity():
    one = run(chain(workload={"rps": 100}, app={"capacity_rps": 100, "replicas": 1}), ticks=3)
    four = run(chain(workload={"rps": 100}, app={"capacity_rps": 100, "replicas": 4}), ticks=3)
    assert one["nodes"]["api"]["utilization"] == pytest.approx(1, abs=0.05)
    assert four["nodes"]["api"]["utilization"] == pytest.approx(0.25, abs=0.05)


def test_down_fault_fails_closed():
    design = chain(app={"fault": {"mode": "down"}, "capacity_rps": 500})
    snap = run(design, ticks=2)
    assert snap["nodes"]["api"]["status"] == "down"
    assert snap["nodes"]["api"]["error_rate"] == pytest.approx(1, abs=0.01)
    assert snap["nodes"]["api"]["throughput_rps"] == pytest.approx(0, abs=0.1)
    assert snap["global"]["error_rate"] == pytest.approx(1, abs=0.05)


def test_load_balancer_skips_dead_target():
    design = Design(
        name="lb",
        workload=Workload(rps=100, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("lb", "lb", capacity_rps=5000, latency_ms=2),
            node("a", "app", replicas=1, capacity_rps=500, latency_ms=10, max_queue=20),
            node("b", "app", replicas=1, capacity_rps=500, latency_ms=10, fault={"mode": "down"}),
        ],
        edges=[
            edge("e0", "users", "lb"),
            edge("e1", "lb", "a"),
            edge("e2", "lb", "b"),
        ],
    )
    snap = run(design, ticks=3)
    assert snap["nodes"]["a"]["arrival_rps"] == pytest.approx(100, abs=1)
    assert snap["nodes"]["b"]["arrival_rps"] == pytest.approx(0, abs=0.1)
    assert snap["nodes"]["b"]["status"] == "down"
    assert snap["global"]["error_rate"] < 0.05


def test_gateway_rate_limit():
    design = Design(
        name="gw",
        workload=Workload(rps=100, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("gw", "gateway", rate_limit_rps=40, capacity_rps=5000, latency_ms=4),
            node("api", "app", replicas=1, capacity_rps=1000, latency_ms=10, max_queue=20),
        ],
        edges=[edge("e1", "users", "gw"), edge("e2", "gw", "api")],
    )
    snap = run(design, ticks=3)
    assert snap["nodes"]["api"]["arrival_rps"] == pytest.approx(40, abs=1)
    assert snap["nodes"]["gw"]["error_rate"] == pytest.approx(0.6, abs=0.05)
    assert snap["global"]["error_rate"] == pytest.approx(0.6, abs=0.05)


def test_queue_does_not_wait_for_worker_and_backlog_grows():
    design = Design(
        name="q",
        workload=Workload(rps=40, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("api", "app", replicas=1, capacity_rps=5000, latency_ms=10, max_queue=20),
            node("queue", "queue", capacity_rps=8000, latency_ms=2, max_queue=5000),
            node("worker", "worker", replicas=1, capacity_rps=5, latency_ms=400, max_queue=20),
        ],
        edges=[
            edge("e1", "users", "api"),
            edge("e2", "api", "queue"),
            edge("e3", "queue", "worker"),
        ],
    )
    snap = run(design, ticks=15)
    assert snap["nodes"]["queue"]["queue"] > 50
    assert snap["global"]["p50_ms"] < snap["nodes"]["worker"]["p50_ms"]
    assert snap["global"]["p50_ms"] < 30
    assert snap["nodes"]["worker"]["p50_ms"] >= 400


def test_retries_amplify_downstream_after_the_first_tick():
    design = Design(
        name="retry",
        workload=Workload(rps=100, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("api", "app", replicas=1, capacity_rps=5000, latency_ms=5, max_queue=20),
            node("db", "db", capacity_rps=30, latency_ms=5, max_queue=10, write_capacity_factor=1),
        ],
        edges=[edge("e1", "users", "api"), edge("e2", "api", "db", retries=4)],
    )
    snaps = trace(design, ticks=6)
    assert snaps[0]["nodes"]["db"]["arrival_rps"] == pytest.approx(100, abs=2)
    assert snaps[-1]["nodes"]["db"]["arrival_rps"] > 200


def test_circuit_breaker_cuts_load_on_the_next_tick():
    design = Design(
        name="br",
        workload=Workload(rps=100, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("api", "app", replicas=1, capacity_rps=5000, latency_ms=5, max_queue=20),
            node("ext", "external", capacity_rps=20, latency_ms=50, max_queue=5),
        ],
        edges=[edge("e1", "users", "api"), edge("e2", "api", "ext", retries=0, circuit_breaker=True)],
    )
    snaps = trace(design, ticks=2)
    assert snaps[0]["nodes"]["ext"]["arrival_rps"] == pytest.approx(100, abs=2)
    assert snaps[1]["nodes"]["ext"]["arrival_rps"] < 15


def test_default_web_is_healthy_and_cold_cache_breaks_the_database():
    healthy = run(web_cache(), ticks=8)
    assert healthy["global"]["error_rate"] < 0.05
    assert healthy["nodes"]["api"]["utilization"] < 0.85
    assert healthy["nodes"]["db"]["utilization"] < 0.7

    broken = run(cache_frio(), ticks=20)
    assert broken["nodes"]["db"]["utilization"] > 1.5
    assert broken["global"]["error_rate"] > 0.2

    fixed = run(apply_fix(cache_frio()), ticks=8)
    assert fixed["nodes"]["db"]["utilization"] < 0.7
    assert fixed["global"]["error_rate"] < 0.08


def test_replica_incident_recovers_when_the_replica_returns():
    broken = run(replica_caida(), ticks=20)
    assert broken["nodes"]["api"]["utilization"] > 1
    assert broken["global"]["error_rate"] > 0.2
    assert broken["global"]["bottleneck_id"] == "api"

    fixed = run(apply_fix(replica_caida()), ticks=8)
    assert fixed["nodes"]["api"]["utilization"] < 0.95
    assert fixed["global"]["error_rate"] < 0.05


def test_retry_storm_is_worse_than_the_fix():
    broken = run(tormenta(), ticks=12)
    fixed = run(apply_fix(tormenta()), ticks=12)
    assert broken["nodes"]["ext"]["arrival_rps"] > 150
    assert broken["global"]["error_rate"] > 0.25
    assert broken["global"]["p50_ms"] > 400
    assert fixed["nodes"]["ext"]["utilization"] < 0.8
    assert fixed["global"]["error_rate"] < 0.1
    assert fixed["global"]["p50_ms"] < 220
    assert broken["global"]["p50_ms"] > fixed["global"]["p50_ms"] * 2


def test_blueprints_survive_a_short_run():
    for design in [*templates(), *incidents()]:
        snap = run(design, ticks=5)
        assert "p50_ms" in snap["global"]
        assert snap["global"]["offered_rps"] == pytest.approx(design.workload.rps)


def test_step_is_deterministic():
    design = web_cache()
    assert run(design, ticks=7)["global"] == run(design, ticks=7)["global"]


def test_wire_timeout_caps_the_caller_and_keeps_the_callee_busy():
    slow = chain(app={"latency_ms": 800, "capacity_rps": 100, "max_queue": 40}, workload={"rps": 40})
    waiting = run(slow, ticks=6)
    assert waiting["global"]["p50_ms"] > 700
    assert waiting["global"]["error_rate"] < 0.05

    capped = slow.model_copy(deep=True)
    capped.edges[0].timeout_ms = 50
    snap = run(capped, ticks=6)
    assert snap["global"]["p50_ms"] <= 50
    assert snap["global"]["p95_ms"] <= 50
    assert snap["global"]["error_rate"] > 0.9
    assert snap["nodes"]["api"]["p50_ms"] > 700
    assert snap["nodes"]["api"]["utilization"] == pytest.approx(waiting["nodes"]["api"]["utilization"], abs=0.02)


def test_zero_timeout_keeps_the_wait():
    design = chain(app={"latency_ms": 800, "capacity_rps": 500}, workload={"rps": 20})
    design.edges[0].timeout_ms = 0
    snap = run(design, ticks=4)
    assert snap["global"]["p50_ms"] > 700
    assert snap["global"]["error_rate"] < 0.05


def _at(snaps, moment: float):
    return next(snap for snap in snaps if abs(snap["schedule"]["time_s"] - moment) < 1e-6)


def test_scheduled_slow_rises_and_falls():
    design = chain(app={"latency_ms": 20, "capacity_rps": 500}, workload={"rps": 30})
    design.schedules = [
        Schedule(id="s1", target="node", target_id="api", kind="slow", start_s=1, duration_s=1, slow_factor=8)
    ]
    snaps = trace(design, ticks=16)
    before, during, after = _at(snaps, 0.8), _at(snaps, 1.2), _at(snaps, 2.2)
    assert before["global"]["p50_ms"] < 40
    assert before["schedule"]["active"] == []
    assert during["global"]["p50_ms"] > 100
    assert during["schedule"]["active"][0]["kind"] == "slow"
    assert after["global"]["p50_ms"] < 40
    assert after["schedule"]["active"] == []


def test_overlapping_faults_keep_the_harsher_one():
    design = chain(app={"latency_ms": 20, "capacity_rps": 500}, workload={"rps": 30})
    design.schedules = [
        Schedule(id="slow", target="node", target_id="api", kind="slow", start_s=0, duration_s=2, slow_factor=6),
        Schedule(id="down", target="node", target_id="api", kind="down", start_s=0.4, duration_s=0.4),
    ]
    snaps = trace(design, ticks=12)
    early, fallen, later = _at(snaps, 0.2), _at(snaps, 0.6), _at(snaps, 1.2)
    assert early["nodes"]["api"]["status"] != "down"
    assert early["global"]["p50_ms"] > 80
    assert early["schedule"]["overlaps"] == []
    assert fallen["nodes"]["api"]["throughput_rps"] == 0
    assert fallen["schedule"]["overlaps"][0]["winner"] == "down"
    assert fallen["schedule"]["overlaps"][0]["loser"] == "slow"
    assert later["nodes"]["api"]["status"] != "down"
    assert later["global"]["p50_ms"] > 80


def test_scheduled_wire_latency_comes_and_goes():
    design = chain(app={"latency_ms": 20, "capacity_rps": 500}, workload={"rps": 20})
    design.schedules = [
        Schedule(
            id="lag",
            target="edge",
            target_id="e1",
            kind="latency",
            start_s=0.4,
            duration_s=0.6,
            extra_latency_ms=300,
        )
    ]
    snaps = trace(design, ticks=10)
    assert _at(snaps, 0.2)["global"]["p50_ms"] < 40
    assert _at(snaps, 0.6)["global"]["p50_ms"] > 300
    assert _at(snaps, 1.2)["global"]["p50_ms"] < 40


def test_loose_timeout_does_not_fail_a_fast_call():
    design = chain()
    design.edges[0].timeout_ms = 500
    snap = run(design, ticks=4)
    assert snap["global"]["p50_ms"] == pytest.approx(30, abs=1)


def test_retry_budget_caps_extra_load():
    open_budget = chain(
        workload={"rps": 20},
        app={"capacity_rps": 15, "replicas": 1, "max_queue": 1},
    )
    open_budget.edges[0].retries = 3
    capped = open_budget.model_copy(deep=True)
    capped.edges[0].retry_budget_rps = 5
    loose = run(open_budget, ticks=12)
    tight = run(capped, ticks=12)
    assert loose["edges"]["e1"]["amplification"] > tight["edges"]["e1"]["amplification"]
    assert tight["nodes"]["api"]["arrival_rps"] < loose["nodes"]["api"]["arrival_rps"]


def test_cold_index_stays_stale_while_the_model_works():
    design = Design(
        workload=Workload(rps=10, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("index", "index", hit_rate=0, latency_ms=5, capacity_rps=500),
            node("model", "model", capacity_rps=40, ttft_ms=20, token_ms=1, context_tokens=8),
        ],
        edges=[edge("e1", "users", "index"), edge("e2", "index", "model")],
    )
    cold = run(design, ticks=4)
    assert cold["nodes"]["index"]["fresh"] == 0
    assert cold["nodes"]["model"]["arrival_rps"] == pytest.approx(10, abs=0.5)
    warm = design.model_copy(deep=True)
    warm.nodes[1].config.hit_rate = 0.9
    warmed = run(warm, ticks=4)
    assert warmed["nodes"]["index"]["fresh"] == pytest.approx(0.9)
    assert warmed["nodes"]["model"]["arrival_rps"] == pytest.approx(10, abs=0.5)


def test_agent_turn_cap_sheds_the_extra():
    design = Design(
        workload=Workload(rps=10, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("agent", "agent", turns=4, max_turns=2, capacity_rps=200, latency_ms=2),
            node("tool", "app", replicas=1, capacity_rps=80, latency_ms=5),
        ],
        edges=[edge("e1", "users", "agent"), edge("e2", "agent", "tool")],
    )
    snap = run(design, ticks=4)
    assert snap["nodes"]["tool"]["arrival_rps"] == pytest.approx(20, abs=1)
    assert snap["nodes"]["agent"]["error_rate"] > 0.2


def test_router_share_moves_the_bottleneck():
    design = Design(
        workload=Workload(rps=20, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("router", "router", easy_ratio=0.1, capacity_rps=1000, latency_ms=1),
            node("small", "model", capacity_rps=40, ttft_ms=5, token_ms=0, context_tokens=0, latency_ms=5),
            node("large", "model", capacity_rps=4, ttft_ms=20, token_ms=0, context_tokens=0, latency_ms=10),
        ],
        edges=[edge("e1", "users", "router"), edge("e2", "router", "small"), edge("e3", "router", "large")],
    )
    heavy = run(design, ticks=5)
    assert heavy["global"]["bottleneck_id"] == "large"
    lighter = design.model_copy(deep=True)
    lighter.nodes[1].config.easy_ratio = 0.9
    moved = run(lighter, ticks=5)
    assert moved["global"]["bottleneck_id"] != "large"


def test_plan_steps_raise_latency_without_tokens():
    short = Design(
        workload=Workload(rps=4, read_ratio=1),
        nodes=[node("users", "traffic"), node("pred", "predictor", latency_ms=10, plan_steps=1, token_ms=9, capacity_rps=40)],
        edges=[edge("e1", "users", "pred")],
    )
    long = short.model_copy(deep=True)
    long.nodes[1].config.plan_steps = 6
    assert run(long, ticks=3)["nodes"]["pred"]["p50_ms"] > run(short, ticks=3)["nodes"]["pred"]["p50_ms"] * 2


def test_prefix_bias_heats_the_first_replica_path():
    design = Design(
        workload=Workload(rps=20, read_ratio=1),
        nodes=[
            node("users", "traffic"),
            node("lb", "lb", prefix_bias=0.8, capacity_rps=1000),
            node("a", "app", replicas=1, capacity_rps=100, latency_ms=5),
            node("b", "app", replicas=1, capacity_rps=100, latency_ms=5),
        ],
        edges=[edge("e1", "users", "lb"), edge("e2", "lb", "a"), edge("e3", "lb", "b")],
    )
    snap = run(design, ticks=3)
    assert snap["nodes"]["a"]["arrival_rps"] > snap["nodes"]["b"]["arrival_rps"] * 2

    assert snap["global"]["error_rate"] < 0.02
