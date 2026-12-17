"""Servicios de AWS para aplicaciones, web e IA.

El tamaño sale de la ficha del servicio. El ritmo en pedidos por segundo no lo
publica AWS: una instancia o una tarea rinden 100 pedidos por segundo por vCPU,
la misma regla de la lista de costos. En las instancias con ráfaga se usa la
línea de base publicada, no el crédito. Lambda atiende un pedido a la vez por
entorno y el tope síncrono publicado es 10 por segundo; la CPU crece con la
memoria y a 1.769 MB hay un vCPU.
"""

from __future__ import annotations

from app.schemas import Design, DesignNode

RPS_PER_VCPU = 100
LAMBDA_MB_PER_VCPU = 1769
LAMBDA_SYNC_RPS = 10

# vCPU, GiB, fracción de línea de base por vCPU. 1 significa CPU fija.
EC2 = {
    "t4g.micro": (2, 1, 0.10),
    "t4g.small": (2, 2, 0.20),
    "t4g.medium": (2, 4, 0.20),
    "m7g.medium": (1, 4, 1.0),
    "m7g.large": (2, 8, 1.0),
}
RDS = {
    "db.t4g.micro": (2, 1, 0.10),
    "db.t4g.small": (2, 2, 0.20),
    "db.m7g.large": (2, 8, 1.0),
}
CACHE = {
    "cache.t4g.micro": 0.5,
    "cache.t4g.small": 1.37,
    "cache.m7g.large": 6.38,
}
FARGATE_GB = {
    0.25: (0.5, 1, 2),
    0.5: (1, 2, 3, 4),
    1: (2, 3, 4, 5, 6, 7, 8),
    2: tuple(range(4, 17)),
    4: tuple(range(8, 31)),
}


def apply_services(design: Design) -> Design:
    for node in design.nodes:
        apply_node(node)
    return design


def apply_node(node: DesignNode) -> None:
    derive = _DERIVE.get(node.service)
    if derive is None:
        return
    data = node.config.model_dump()
    data.update(derive(node.service_config or {}))
    node.config = node.config.__class__(**data)


def _num(cfg: dict, key: str, default: float) -> float:
    try:
        return float(cfg.get(key, default))
    except (TypeError, ValueError):
        return float(default)


def _pace(vcpu: float, baseline: float) -> float:
    return RPS_PER_VCPU * vcpu * baseline


def _ec2(cfg: dict) -> dict:
    spec = EC2.get(str(cfg.get("instance_type", "m7g.medium")), EC2["m7g.medium"])
    return {
        "replicas": max(1, int(_num(cfg, "count", 1))),
        "capacity_rps": _pace(spec[0], spec[2]),
        "latency_ms": max(1.0, _num(cfg, "duration_ms", 20)),
    }


def _lambda(cfg: dict) -> dict:
    memory = min(10240.0, max(128.0, _num(cfg, "memory_mb", 1769)))
    duration = max(1.0, _num(cfg, "duration_ms", 20))
    timeout_ms = min(1800.0, max(1.0, _num(cfg, "timeout_s", 3))) * 1000
    latency = duration * (LAMBDA_MB_PER_VCPU / memory)
    pace = 0.0 if latency >= timeout_ms else min(LAMBDA_SYNC_RPS, 1000.0 / latency)
    return {
        "replicas": max(1, int(_num(cfg, "concurrency", 1))),
        "capacity_rps": pace,
        "latency_ms": latency,
        "timeout_ms": timeout_ms,
    }


def _fargate(cfg: dict) -> dict:
    cpu = _num(cfg, "vcpu", 1)
    if cpu not in FARGATE_GB:
        cpu = 1
    choices = FARGATE_GB[cpu]
    memory = _num(cfg, "memory_gb", choices[0])
    if memory not in choices:
        memory = choices[0]
    return {
        "replicas": max(1, int(_num(cfg, "desired", 1))),
        "capacity_rps": RPS_PER_VCPU * cpu,
        "latency_ms": max(1.0, _num(cfg, "duration_ms", 28)),
    }


def _rds(cfg: dict) -> dict:
    spec = RDS.get(str(cfg.get("instance_class", "db.m7g.large")), RDS["db.m7g.large"])
    return {
        "replicas": 1,
        "capacity_rps": _pace(spec[0], spec[2]),
        "latency_ms": 8,
        "write_latency_ms": 8,
        "write_capacity_factor": 1,
    }


def _cache(cfg: dict) -> dict:
    node_type = str(cfg.get("node_type", "cache.t4g.micro"))
    if node_type not in CACHE:
        node_type = "cache.t4g.micro"
    return {
        "replicas": max(1, int(_num(cfg, "nodes", 1))),
        "hit_rate": min(1.0, max(0.0, _num(cfg, "hit_rate", 0.92))),
        "latency_ms": 2,
        "capacity_rps": 5000,
    }


def _sqs(cfg: dict) -> dict:
    fifo = str(cfg.get("queue_type", "standard")) == "fifo"
    return {
        "replicas": 1,
        "capacity_rps": 3000 if fifo else 100000,
        "max_queue": 120000,
        "latency_ms": 2,
    }


def _dynamo(cfg: dict) -> dict:
    rcu = max(1.0, _num(cfg, "rcu", 1))
    wcu = max(1.0, _num(cfg, "wcu", 1))
    read = rcu if str(cfg.get("consistency", "strong")) != "eventual" else rcu * 2
    return {
        "replicas": 1,
        "capacity_rps": read,
        "write_capacity_factor": wcu / read,
        "latency_ms": 8,
        "write_latency_ms": 8,
        "max_queue": 1,
    }


def _cloudfront(cfg: dict) -> dict:
    return {
        "replicas": 1,
        "hit_rate": min(1.0, max(0.0, _num(cfg, "hit_rate", 0.55))),
        "latency_ms": 18,
        "capacity_rps": 8000,
    }


def _alb(_cfg: dict) -> dict:
    return {"replicas": 1, "latency_ms": 2, "capacity_rps": 10000, "prefix_bias": 0}


def _apigw(cfg: dict) -> dict:
    return {
        "replicas": 1,
        "rate_limit_rps": max(1.0, _num(cfg, "rate_rps", 10000)),
        "latency_ms": 4,
        "capacity_rps": 4000,
    }


def _bedrock(cfg: dict) -> dict:
    return {
        "replicas": 1,
        "capacity_rps": 20,
        "latency_ms": 0,
        "ttft_ms": max(0.0, _num(cfg, "ttft_ms", 40)),
        "token_ms": max(0.0, _num(cfg, "token_ms", 2)),
        "context_tokens": max(0.0, _num(cfg, "max_tokens", 64)),
    }


def _kb(cfg: dict) -> dict:
    return {
        "replicas": 1,
        "capacity_rps": 2000,
        "latency_ms": 8,
        "hit_rate": min(1.0, max(0.0, _num(cfg, "hit_rate", 0.2))),
    }


def _agent(cfg: dict) -> dict:
    turns = max(1, int(_num(cfg, "turns", 4)))
    cap = max(1, int(_num(cfg, "max_turns", 4)))
    return {
        "replicas": 1,
        "capacity_rps": 80,
        "latency_ms": 6,
        "turns": min(turns, cap),
        "max_turns": cap,
    }


_DERIVE = {
    "ec2": _ec2,
    "lambda": _lambda,
    "fargate": _fargate,
    "rds": _rds,
    "elasticache": _cache,
    "sqs": _sqs,
    "dynamodb": _dynamo,
    "cloudfront": _cloudfront,
    "alb": _alb,
    "apigateway": _apigw,
    "bedrock": _bedrock,
    "bedrock-kb": _kb,
    "bedrock-agent": _agent,
}
