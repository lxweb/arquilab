from app.aws_services import apply_node
from app.copybook import text
from app.schemas import (
    Design,
    DesignEdge,
    DesignNode,
    EdgePatch,
    FaultModel,
    Fix,
    KindInfo,
    NodeConfig,
    NodePatch,
    NodeType,
    Schedule,
    Workload,
)

BASE = dict(
    replicas=1,
    capacity_rps=100,
    latency_ms=10,
    max_queue=200,
    hit_rate=0.9,
    rate_limit_rps=1000,
    write_latency_ms=12,
    write_capacity_factor=0.4,
    timeout_ms=800,
)

KIND_DEFAULTS: dict[str, dict] = {
    "traffic": dict(replicas=1, capacity_rps=1_000_000, latency_ms=0, max_queue=1, timeout_ms=1),
    "cdn": dict(capacity_rps=8000, latency_ms=18, hit_rate=0.55, max_queue=400),
    "lb": dict(capacity_rps=10000, latency_ms=2, max_queue=200),
    "gateway": dict(capacity_rps=4000, latency_ms=4, rate_limit_rps=2000, max_queue=300),
    "app": dict(replicas=2, capacity_rps=90, latency_ms=28, max_queue=160),
    "cache": dict(capacity_rps=5000, latency_ms=2, hit_rate=0.92, max_queue=200),
    "db": dict(capacity_rps=100, latency_ms=8, write_latency_ms=16, write_capacity_factor=0.5, max_queue=80),
    "queue": dict(capacity_rps=8000, latency_ms=2, max_queue=5000),
    "worker": dict(replicas=2, capacity_rps=30, latency_ms=40, max_queue=200),
    "external": dict(capacity_rps=40, latency_ms=120, max_queue=40),
    "model": dict(capacity_rps=20, latency_ms=30, ttft_ms=40, token_ms=2, context_tokens=64, max_queue=40),
    "index": dict(capacity_rps=2000, latency_ms=8, hit_rate=0.2, max_queue=100),
    "agent": dict(capacity_rps=80, latency_ms=6, turns=4, max_turns=4, max_queue=40),
    "router": dict(capacity_rps=5000, latency_ms=1, easy_ratio=0.9, max_queue=20),
    "predictor": dict(capacity_rps=40, latency_ms=15, plan_steps=4, max_queue=20),
}

KINDS = ("traffic", "cdn", "lb", "gateway", "app", "cache", "db", "queue", "worker", "external", "model", "index", "agent", "router", "predictor")


def config_for(kind: str, **overrides) -> NodeConfig:
    data = {**BASE, **KIND_DEFAULTS[kind], **overrides}
    return NodeConfig(**data)


def kinds(lang: str = "es") -> list[KindInfo]:
    copy = text(lang)
    return [
        KindInfo(type=kind, label=copy[f"kind_{kind}"], blurb=copy[f"blurb_{kind}"], defaults=config_for(kind))
        for kind in KINDS
    ]


def N(node_id: str, kind: NodeType, name: str, x: float, y: float, **cfg) -> DesignNode:
    fault = cfg.pop("fault", None)
    service = cfg.pop("service", "")
    service_config = cfg.pop("service_config", None) or {}
    node = DesignNode(
        id=node_id,
        type=kind,
        name=name,
        x=x,
        y=y,
        config=config_for(kind, **cfg),
        fault=FaultModel(**fault) if fault else FaultModel(),
        service=service,
        service_config=service_config,
    )
    apply_node(node)
    return node


def E(
    edge_id: str,
    source: str,
    target: str,
    reads: bool = True,
    writes: bool = True,
    retries: int = 0,
    circuit_breaker: bool = False,
    timeout_ms: float = 0,
    retry_budget_rps: float = 0,
    retry_backoff: float = 1,
) -> DesignEdge:
    return DesignEdge(
        id=edge_id,
        source=source,
        target=target,
        reads=reads,
        writes=writes,
        retries=retries,
        circuit_breaker=circuit_breaker,
        timeout_ms=timeout_ms,
        retry_budget_rps=retry_budget_rps,
        retry_backoff=retry_backoff,
    )


def web_cache(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="web-cache",
        name=copy["web_cache_name"],
        story=copy["web_cache_story"],
        workload=Workload(rps=220, read_ratio=0.9),
        nodes=[
            N("users", "traffic", copy["users"], 0, 180),
            N("cdn", "cdn", "CDN", 280, 180, hit_rate=0.55, latency_ms=18),
            N("lb", "lb", copy["lb"], 560, 180),
            N("api", "app", "API", 840, 180, replicas=2, capacity_rps=90, latency_ms=28, max_queue=160),
            N("cache", "cache", "Redis", 1140, 40, hit_rate=0.92, latency_ms=2),
            N("db", "db", "Postgres", 1460, 220, capacity_rps=100, latency_ms=8, write_latency_ms=16, write_capacity_factor=0.5, max_queue=80),
        ],
        edges=[
            E("e1", "users", "cdn"),
            E("e2", "cdn", "lb"),
            E("e3", "lb", "api"),
            E("e4", "api", "cache", reads=True, writes=False),
            E("e5", "cache", "db", reads=True, writes=False),
            E("e6", "api", "db", reads=False, writes=True),
        ],
    )


def cola(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="cola",
        name=copy["cola_name"],
        story=copy["cola_story"],
        workload=Workload(rps=40, read_ratio=0.7),
        nodes=[
            N("users", "traffic", copy["users"], 0, 160),
            N("gw", "gateway", "Gateway", 280, 160, rate_limit_rps=500, latency_ms=4),
            N("api", "app", "API", 560, 160, replicas=2, capacity_rps=80, latency_ms=16, max_queue=100),
            N("db", "db", "Postgres", 860, 20, capacity_rps=120, latency_ms=8),
            N("queue", "queue", copy["queue"], 860, 300),
            N("worker", "worker", "Worker", 1160, 300, replicas=2, capacity_rps=30, latency_ms=45),
        ],
        edges=[
            E("e1", "users", "gw"),
            E("e2", "gw", "api"),
            E("e3", "api", "db"),
            E("e4", "api", "queue"),
            E("e5", "queue", "worker"),
        ],
    )


def monolito(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="monolito",
        name=copy["monolith_name"],
        story=copy["monolith_story"],
        workload=Workload(rps=40, read_ratio=0.8),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("api", "app", "App", 380, 180, replicas=1, capacity_rps=50, latency_ms=35, max_queue=40),
            N("db", "db", "Postgres", 740, 180, capacity_rps=80, latency_ms=12, write_latency_ms=20, write_capacity_factor=0.5),
        ],
        edges=[
            E("e1", "users", "api"),
            E("e2", "api", "db"),
        ],
    )


def micro(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="micro",
        name=copy["micro_name"],
        story=copy["micro_story"],
        workload=Workload(rps=36, read_ratio=0.65),
        nodes=[
            N("users", "traffic", copy["users"], 0, 200),
            N("gw", "gateway", "Gateway", 260, 200, rate_limit_rps=400),
            N("orders", "app", copy["orders"], 520, 200, replicas=2, capacity_rps=40, latency_ms=24),
            N("odb", "db", copy["orders_db"], 820, 20, capacity_rps=150, latency_ms=8),
            N("pay", "app", copy["payments"], 820, 200, replicas=2, capacity_rps=40, latency_ms=30),
            N("pdb", "db", copy["payments_db"], 1120, 200, capacity_rps=120, latency_ms=8),
            N("queue", "queue", copy["mail_queue"], 820, 400),
            N("mail", "worker", "Mailer", 1120, 400, replicas=2, capacity_rps=22, latency_ms=35),
        ],
        edges=[
            E("e1", "users", "gw"),
            E("e2", "gw", "orders"),
            E("e3", "orders", "odb"),
            E("e4", "orders", "pay"),
            E("e5", "pay", "pdb"),
            E("e6", "orders", "queue"),
            E("e7", "queue", "mail"),
        ],
    )


def cache_frio(lang: str = "es") -> Design:
    copy = text(lang)
    design = web_cache(lang).model_copy(deep=True)
    design.slug = "cache-frio"
    design.name = copy["cold_name"]
    design.story = copy["cold_story"]
    design.workload.rps = 420
    for node in design.nodes:
        if node.type in ("cdn", "cache"):
            node.config.hit_rate = 0
    design.fix = Fix(
        summary=copy["cold_fix"],
        workload={"rps": 220},
        nodes={
            "cdn": NodePatch(config={"hit_rate": 0.55}),
            "cache": NodePatch(config={"hit_rate": 0.92}),
        },
    )
    return design


def replica_caida(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="replica-caida",
        name=copy["replica_name"],
        story=copy["replica_story"],
        workload=Workload(rps=170, read_ratio=0.95),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("lb", "lb", copy["lb"], 340, 180),
            N(
                "api",
                "app",
                "API",
                640,
                180,
                replicas=2,
                capacity_rps=100,
                latency_ms=25,
                max_queue=80,
                fault={"mode": "degraded", "replicas_killed": 1, "slow_factor": 4},
            ),
            N("db", "db", "Postgres", 960, 180, capacity_rps=400, latency_ms=6, write_capacity_factor=0.5),
        ],
        edges=[
            E("e1", "users", "lb"),
            E("e2", "lb", "api"),
            E("e3", "api", "db"),
        ],
        fix=Fix(
            summary=copy["replica_fix"],
            nodes={"api": NodePatch(fault={"mode": "ok", "replicas_killed": 0})},
        ),
    )


def tormenta(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="tormenta",
        name=copy["storm_name"],
        story=copy["storm_story"],
        workload=Workload(rps=100, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 0, 180),
            N("gw", "gateway", "Gateway", 280, 180, rate_limit_rps=2000, latency_ms=4),
            N("api", "app", "API", 560, 180, replicas=3, capacity_rps=150, latency_ms=28, max_queue=100),
            N(
                "ext",
                "external",
                copy["provider"],
                880,
                180,
                capacity_rps=200,
                latency_ms=80,
                max_queue=30,
                fault={"mode": "slow", "slow_factor": 5},
            ),
        ],
        edges=[
            E("e1", "users", "gw"),
            E("e2", "gw", "api"),
            E("e3", "api", "ext", retries=3, circuit_breaker=False),
        ],
        fix=Fix(
            summary=copy["storm_fix"],
            nodes={"ext": NodePatch(fault={"mode": "ok"})},
            edges={"e3": EdgePatch(retries=0, circuit_breaker=True)},
        ),
    )


def lenta(lang: str = "es") -> Design:
    copy = text(lang)
    slow = E("e2", "api", "ext")
    slow.timeout_ms = 0
    return Design(
        slug="lenta",
        name=copy["slow_name"],
        story=copy["slow_story"],
        workload=Workload(rps=25, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("api", "app", "API", 360, 180, replicas=2, capacity_rps=40, latency_ms=20, max_queue=30),
            N("ext", "external", copy["provider"], 700, 180, capacity_rps=30, latency_ms=700, max_queue=10),
        ],
        edges=[E("e1", "users", "api"), slow],
        fix=Fix(summary=copy["slow_fix"], edges={"e2": EdgePatch(timeout_ms=40)}),
    )


def pico(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="pico",
        name=copy["spike_name"],
        story=copy["spike_story"],
        workload=Workload(rps=180, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("gw", "gateway", "Gateway", 340, 180, rate_limit_rps=5000, latency_ms=3),
            N("api", "app", "API", 660, 180, replicas=1, capacity_rps=40, latency_ms=20, max_queue=20),
        ],
        edges=[E("e1", "users", "gw"), E("e2", "gw", "api")],
        fix=Fix(summary=copy["spike_fix"], nodes={"gw": NodePatch(config={"rate_limit_rps": 80})}),
    )


def cola_sin_workers(lang: str = "es") -> Design:
    copy = text(lang)
    return Design(
        slug="cola-sin-workers",
        name=copy["backlog_name"],
        story=copy["backlog_story"],
        workload=Workload(rps=40, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("api", "app", "API", 320, 180, replicas=2, capacity_rps=80, latency_ms=12),
            N("queue", "queue", copy["queue"], 600, 180, max_queue=5000),
            N("worker", "worker", "Worker", 900, 180, replicas=1, capacity_rps=8, latency_ms=30),
        ],
        edges=[E("e1", "users", "api"), E("e2", "api", "queue"), E("e3", "queue", "worker")],
        fix=Fix(summary=copy["backlog_fix"], nodes={"worker": NodePatch(config={"replicas": 4})}),
    )


def ai_templates(lang: str = "es") -> list[Design]:
    copy = text(lang)
    solo = Design(
        slug="modelo",
        name=copy["solo_model_name"],
        story=copy["solo_model_story"],
        workload=Workload(rps=8, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("model", "model", "Modelo", 360, 180, capacity_rps=12, ttft_ms=40, token_ms=2, context_tokens=32),
        ],
        edges=[E("e1", "users", "model")],
    )
    rag = Design(
        slug="rag",
        name=copy["rag_name"],
        story=copy["rag_story"],
        workload=Workload(rps=12, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("index", "index", "Índice", 340, 180, hit_rate=0, latency_ms=6, capacity_rps=500),
            N("model", "model", "Modelo", 660, 180, capacity_rps=20, ttft_ms=30, token_ms=1, context_tokens=16),
        ],
        edges=[E("e1", "users", "index"), E("e2", "index", "model")],
    )
    agents = Design(
        slug="agentes",
        name=copy["agents_name"],
        story=copy["agents_story"],
        workload=Workload(rps=10, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("agent", "agent", "Agente", 340, 180, turns=4, max_turns=4, capacity_rps=100, latency_ms=4),
            N("tool", "app", "Herramienta", 660, 180, replicas=1, capacity_rps=15, latency_ms=20, max_queue=20),
        ],
        edges=[E("e1", "users", "agent"), E("e2", "agent", "tool")],
    )
    cascade = Design(
        slug="cascada",
        name=copy["cascade_name"],
        story=copy["cascade_story"],
        workload=Workload(rps=30, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 160),
            N("router", "router", "Router", 320, 160, easy_ratio=0.1),
            N("small", "model", "Chico", 620, 40, capacity_rps=40, ttft_ms=10, token_ms=1, context_tokens=8),
            N("large", "model", "Grande", 620, 280, capacity_rps=8, ttft_ms=80, token_ms=4, context_tokens=32),
        ],
        edges=[E("e1", "users", "router"), E("e2", "router", "small"), E("e3", "router", "large")],
    )
    tiers = Design(
        slug="dos-pisos",
        name=copy["tiers_name"],
        story=copy["tiers_story"],
        workload=Workload(rps=24, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 160),
            N("router", "router", "Router", 320, 160, easy_ratio=0.75),
            N("small", "model", "Chico", 640, 40, capacity_rps=30, ttft_ms=8, token_ms=1, context_tokens=8),
            N("large", "model", "Grande", 640, 300, capacity_rps=6, ttft_ms=90, token_ms=3, context_tokens=40),
        ],
        edges=[E("e1", "users", "router"), E("e2", "router", "small"), E("e3", "router", "large")],
    )
    jepa = Design(
        slug="jepa",
        name=copy["jepa_name"],
        story=copy["jepa_story"],
        workload=Workload(rps=6, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("predictor", "predictor", "JEPA", 360, 180, latency_ms=20, plan_steps=2, token_ms=0, capacity_rps=20),
            N("act", "app", "Acción", 680, 180, replicas=1, capacity_rps=30, latency_ms=15),
        ],
        edges=[E("e1", "users", "predictor"), E("e2", "predictor", "act")],
    )
    return [solo, rag, agents, cascade, tiers, jepa]


def aws_architectures(lang: str = "es") -> list[Design]:
    copy = text(lang)
    shed = Design(
        slug="aws-descarte",
        family="aws",
        name=copy["aws_shed_name"],
        story=copy["aws_shed_story"],
        workload=Workload(rps=160, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("gw", "gateway", "API Gateway", 340, 180, service="apigateway", service_config={"rate_rps": 80}),
            N("api", "app", "EC2", 680, 180, service="ec2", service_config={"instance_type": "m7g.large", "count": 1, "duration_ms": 20}),
        ],
        edges=[E("e1", "users", "gw"), E("e2", "gw", "api")],
    )
    retry = Design(
        slug="aws-reintento",
        family="aws",
        name=copy["aws_retry_name"],
        story=copy["aws_retry_story"],
        workload=Workload(rps=20, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("api", "app", "Lambda", 360, 180, service="lambda", service_config={"memory_mb": 1769, "duration_ms": 12, "timeout_s": 3, "concurrency": 10}),
            N("ext", "external", "Proveedor", 720, 180, capacity_rps=12, latency_ms=40, max_queue=4),
        ],
        edges=[
            E("e1", "users", "api"),
            E("e2", "api", "ext", retries=3, timeout_ms=80, retry_budget_rps=6, retry_backoff=2),
        ],
    )
    pace = Design(
        slug="aws-cola",
        family="aws",
        name=copy["aws_queue_name"],
        story=copy["aws_queue_story"],
        workload=Workload(rps=30, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("api", "app", "Acepta", 320, 180, service="lambda", service_config={"memory_mb": 1769, "duration_ms": 12, "timeout_s": 3, "concurrency": 10}),
            N("queue", "queue", "SQS", 600, 180, service="sqs", service_config={"queue_type": "standard"}),
            N("worker", "app", "Consume", 900, 180, service="lambda", service_config={"memory_mb": 1769, "duration_ms": 25, "timeout_s": 3, "concurrency": 8}),
        ],
        edges=[E("e1", "users", "api"), E("e2", "api", "queue"), E("e3", "queue", "worker")],
    )
    static = Design(
        slug="aws-estabilidad",
        family="aws",
        name=copy["aws_static_name"],
        story=copy["aws_static_story"],
        workload=Workload(rps=70, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("lb", "lb", "ALB", 340, 180, service="alb"),
            N("api", "app", "EC2", 680, 180, service="ec2", service_config={"instance_type": "m7g.medium", "count": 3, "duration_ms": 18}),
        ],
        edges=[E("e1", "users", "lb"), E("e2", "lb", "api")],
        schedules=[
            Schedule(id="s1", target="node", target_id="api", kind="degraded", start_s=1, duration_s=2, replicas_killed=1),
        ],
    )
    kv = Design(
        slug="aws-clave-valor",
        family="aws",
        name=copy["aws_kv_name"],
        story=copy["aws_kv_story"],
        workload=Workload(rps=60, read_ratio=1),
        nodes=[
            N("users", "traffic", copy["users"], 40, 180),
            N("api", "app", "Lambda", 340, 180, service="lambda", service_config={"memory_mb": 1769, "duration_ms": 8, "timeout_s": 3, "concurrency": 10}),
            N("table", "db", "DynamoDB", 680, 180, service="dynamodb", service_config={"rcu": 150, "wcu": 40, "consistency": "strong"}),
        ],
        edges=[E("e1", "users", "api"), E("e2", "api", "table")],
    )
    web = Design(
        slug="aws-web",
        family="aws",
        name=copy["aws_web_name"],
        story=copy["aws_web_story"],
        workload=Workload(rps=220, read_ratio=0.9),
        nodes=[
            N("users", "traffic", copy["users"], 0, 180),
            N("cdn", "cdn", "CloudFront", 260, 180, service="cloudfront", service_config={"hit_rate": 0.55}),
            N("lb", "lb", "ALB", 520, 180, service="alb"),
            N("api", "app", "Fargate", 800, 180, service="fargate", service_config={"vcpu": 1, "memory_gb": 2, "desired": 3, "duration_ms": 28}),
            N("cache", "cache", "ElastiCache", 1100, 40, service="elasticache", service_config={"node_type": "cache.t4g.micro", "nodes": 1, "hit_rate": 0.92}),
            N("db", "db", "RDS", 1420, 220, service="rds", service_config={"instance_class": "db.m7g.large", "storage_gb": 20}),
            N("queue", "queue", "SQS", 1100, 360, service="sqs", service_config={"queue_type": "standard"}),
            N("worker", "app", "Lambda", 1420, 360, service="lambda", service_config={"memory_mb": 1769, "duration_ms": 30, "timeout_s": 3, "concurrency": 6}),
        ],
        edges=[
            E("e1", "users", "cdn"),
            E("e2", "cdn", "lb"),
            E("e3", "lb", "api"),
            E("e4", "api", "cache", reads=True, writes=False),
            E("e5", "cache", "db", reads=True, writes=False),
            E("e6", "api", "db", reads=False, writes=True),
            E("e7", "api", "queue", reads=False, writes=True),
            E("e8", "queue", "worker"),
        ],
    )
    return [shed, retry, pace, static, kv, web]


def templates(lang: str = "es") -> list[Design]:
    return [web_cache(lang), cola(lang), monolito(lang), micro(lang), *ai_templates(lang), *aws_architectures(lang)]


STUDY_ORDER = ("cache-frio", "replica-caida", "lenta", "pico", "cola-sin-workers", "tormenta")


def study_slugs() -> list[str]:
    return list(STUDY_ORDER)


def incidents(lang: str = "es") -> list[Design]:
    built = {
        "cache-frio": cache_frio(lang),
        "replica-caida": replica_caida(lang),
        "lenta": lenta(lang),
        "pico": pico(lang),
        "cola-sin-workers": cola_sin_workers(lang),
        "tormenta": tormenta(lang),
    }
    return [built[slug] for slug in STUDY_ORDER]


def find_blueprint(slug: str, lang: str = "es") -> Design | None:
    for design in [*templates(lang), *incidents(lang)]:
        if design.slug == slug:
            return design
    return None


def apply_fix(design: Design) -> Design:
    if design.fix is None:
        return design
    updated = design.model_copy(deep=True)
    fix = design.fix
    if "rps" in fix.workload:
        updated.workload.rps = float(fix.workload["rps"])
    if "read_ratio" in fix.workload:
        updated.workload.read_ratio = float(fix.workload["read_ratio"])
    nodes = {node.id: node for node in updated.nodes}
    for node_id, patch in fix.nodes.items():
        node = nodes[node_id]
        for key, value in patch.config.items():
            setattr(node.config, key, value)
        for key, value in patch.fault.items():
            setattr(node.fault, key, value)
    edges = {edge.id: edge for edge in updated.edges}
    for edge_id, patch in fix.edges.items():
        edge = edges[edge_id]
        for key, value in patch.model_dump(exclude_none=True).items():
            setattr(edge, key, value)
    updated.story = ""
    updated.fix = None
    return updated
