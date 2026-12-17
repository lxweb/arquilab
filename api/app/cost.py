"""Costo mensual de un proyecto a partir de la lista local de precios.

Los números salen de prices.json, leída el 17 de diciembre de 2026 en las fichas
públicas. No hay llamada de red. El estudio no debería mostrar este resultado:
la puerta lo esconde. Un diseño se cobra como si fuera lo único de la cuenta,
así el tramo gratis de cada ficha se aplica una sola vez.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.aws_services import apply_services
from app.schemas import Design, DesignNode

HOURS = 730
SECONDS = HOURS * 3600
CONTAINER = {"app", "worker", "model", "agent", "predictor"}
SKIP = {"traffic", "external"}


@lru_cache(maxsize=1)
def _catalog() -> dict:
    return json.loads((Path(__file__).with_name("prices.json")).read_text())


def _money(value: float) -> float:
    return round(value + 1e-9, 2)


def _size(capacity: float) -> tuple[float, float]:
    if capacity <= 25:
        return 0.25, 0.5
    if capacity <= 50:
        return 0.5, 1
    if capacity <= 100:
        return 1, 2
    if capacity <= 200:
        return 2, 4
    return 4, 8


def _pick(rows: list[dict], capacity: float) -> dict:
    for row in rows:
        limit = row["up_to_rps"]
        if limit is None or capacity <= limit:
            return row
    return rows[-1]


def _requests(design: Design) -> float:
    return max(0.0, float(design.workload.rps)) * SECONDS


def _line(name: str, sku: str, usd: float) -> dict:
    return {"name": name, "sku": sku, "usd": _money(usd)}


def _containers(design: Design) -> list[DesignNode]:
    return [node for node in design.nodes if node.type in CONTAINER]


def _aws(design: Design, catalog: dict) -> dict:
    price = catalog["aws"]
    lines = []
    omitted = _unpriced(design, {"fargate", "rds", "elasticache", "sqs", "alb", "apigateway"})
    for node in _containers(design):
        if node.service:
            continue
        vcpu, gib = _size(node.config.capacity_rps)
        replicas = max(1, int(node.config.replicas))
        usd = replicas * HOURS * (vcpu * price["fargate_vcpu_hour"] + gib * price["fargate_gb_hour"])
        lines.append(_line(node.name, f"Fargate {vcpu:g} vCPU / {gib:g} GiB × {replicas}", usd))
    for node in design.nodes:
        if node.service != "fargate":
            continue
        vcpu = float(node.service_config.get("vcpu", 1))
        gib = float(node.service_config.get("memory_gb", 2))
        replicas = max(1, int(node.config.replicas))
        usd = replicas * HOURS * (vcpu * price["fargate_vcpu_hour"] + gib * price["fargate_gb_hour"])
        lines.append(_line(node.name, f"Fargate {vcpu:g} vCPU / {gib:g} GB × {replicas}", usd))
    for node in design.nodes:
        if node.type != "db" or node.service:
            continue
        chosen = _pick(price["db"], node.config.capacity_rps * max(1, node.config.replicas))
        usd = chosen["hour"] * HOURS + price["db_gp3_gb_month"] * catalog["disk_gb"]
        lines.append(_line(node.name, f"{chosen['id']} + {catalog['disk_gb']} GB gp3", usd))
    for node in design.nodes:
        if node.service != "rds":
            continue
        chosen = next((row for row in price["db"] if row["id"] == node.service_config.get("instance_class")), price["db"][-1])
        disk = max(20.0, float(node.service_config.get("storage_gb", catalog["disk_gb"])))
        usd = chosen["hour"] * HOURS + price["db_gp3_gb_month"] * disk
        lines.append(_line(node.name, f"{chosen['id']} + {disk:g} GB gp3", usd))
    for node in design.nodes:
        if node.type != "cache" or node.service:
            continue
        replicas = max(1, int(node.config.replicas))
        lines.append(_line(node.name, f"{price['cache_id']} × {replicas}", price["cache_hour"] * HOURS * replicas))
    for node in design.nodes:
        if node.service != "elasticache":
            continue
        chosen = next((row for row in price["cache"] if row["id"] == node.service_config.get("node_type")), None)
        if chosen is None:
            if "elasticache" not in omitted:
                omitted.append("elasticache")
            continue
        replicas = max(1, int(node.config.replicas))
        lines.append(_line(node.name, f"{chosen['id']} × {replicas}", chosen["hour"] * HOURS * replicas))
    queued = [node for node in design.nodes if node.type == "queue"]
    if queued and not any(node.service == "sqs" and node.service_config.get("queue_type") == "fifo" for node in queued):
        ops = _requests(design) * 2
        paid = max(0.0, ops - price["sqs_free_requests"])
        lines.append(_line("Cola", "SQS estándar, enviar y recibir", paid * price["sqs_per_request"]))
    elif any(node.service == "sqs" and node.service_config.get("queue_type") == "fifo" for node in queued):
        omitted.append("fifo")
    rps = max(0.0, float(design.workload.rps))
    for node in design.nodes:
        if node.type not in {"lb", "router"}:
            continue
        lcu = rps / 25
        usd = price["alb_hour"] * HOURS + price["alb_lcu_hour"] * lcu * HOURS
        lines.append(_line(node.name, "ALB, 1 LCU cada 25 req/s", usd))
    for node in design.nodes:
        if node.type != "gateway":
            continue
        lines.append(_line(node.name, "API Gateway HTTP", _requests(design) * price["http_api_per_request"]))
    return _cloud("aws", price["region"], lines, omitted)


def _google(design: Design, catalog: dict) -> dict:
    price = catalog["google"]
    lines = []
    omitted = _unpriced(design, set())
    for node in _containers(design):
        if node.service:
            continue
        vcpu, gib = _size(node.config.capacity_rps)
        replicas = max(1, int(node.config.replicas))
        seconds = replicas * SECONDS
        usd = seconds * (vcpu * price["run_vcpu_second"] + gib * price["run_gib_second"])
        lines.append(_line(node.name, f"Cloud Run {vcpu:g} vCPU / {gib:g} GiB × {replicas}", usd))
    for node in design.nodes:
        if node.type != "db" or node.service:
            continue
        chosen = _pick(price["sql"], node.config.capacity_rps * max(1, node.config.replicas))
        usd = HOURS * (chosen["vcpu"] * price["sql_vcpu_hour"] + chosen["gib"] * price["sql_gib_hour"])
        usd += catalog["disk_gb"] * price["sql_ssd_gib_hour"] * HOURS
        lines.append(_line(node.name, f"Cloud SQL {chosen['id']} + {catalog['disk_gb']} GiB", usd))
    for node in design.nodes:
        if node.type != "cache" or node.service:
            continue
        replicas = max(1, int(node.config.replicas))
        gib = price["redis_gib"] * replicas
        lines.append(_line(node.name, f"Memorystore Basic M1 {gib:g} GiB", gib * price["redis_basic_m1_gib_hour"] * HOURS))
    if any(node.type == "queue" and not node.service for node in design.nodes):
        gib = _requests(design) * 2 * 1024 / (1024 ** 3)
        paid = max(0.0, gib - price["pubsub_free_gib"])
        lines.append(_line("Cola", "Pub/Sub, 1 KB por mensaje", paid / 1024 * price["pubsub_per_tib"]))
    calls = _requests(design)
    for node in design.nodes:
        if node.type != "gateway" or node.service:
            continue
        rest = calls
        usd = 0.0
        free = min(rest, price["api_free_calls"])
        rest -= free
        band = min(rest, price["api_after_calls"] - price["api_free_calls"])
        usd += band / 1_000_000 * price["api_per_million"]
        rest -= band
        usd += max(0.0, rest) / 1_000_000 * price["api_per_million_after"]
        lines.append(_line(node.name, "API Gateway", usd))
    return _cloud("google", price["region"], lines, omitted)


def _azure(design: Design, catalog: dict) -> dict:
    price = catalog["azure"]
    lines = []
    containers = [node for node in _containers(design) if not node.service]
    omitted = _unpriced(design, set())
    for node in containers:
        vcpu, gib = _size(node.config.capacity_rps)
        replicas = max(1, int(node.config.replicas))
        seconds = replicas * SECONDS
        usd = seconds * (vcpu * price["aca_vcpu_second"] + gib * price["aca_gib_second"])
        lines.append(_line(node.name, f"Container Apps {vcpu:g} vCPU / {gib:g} GiB × {replicas}", usd))
    if containers:
        lines.append(_line("Pedidos", "Container Apps, pedidos del diseño", _requests(design) / 1_000_000 * price["aca_per_million_requests"]))
    for node in design.nodes:
        if node.type != "db" or node.service:
            continue
        chosen = _pick(price["db"], node.config.capacity_rps * max(1, node.config.replicas))
        usd = chosen["hour"] * HOURS + price["db_gb_month"] * catalog["disk_gb"]
        lines.append(_line(node.name, f"{chosen['id']} + {catalog['disk_gb']} GB", usd))
    for node in design.nodes:
        if node.type != "cache" or node.service:
            continue
        replicas = max(1, int(node.config.replicas))
        lines.append(_line(node.name, f"{price['redis_id']} × {replicas}", price["redis_hour"] * HOURS * replicas))
    if any(node.type == "queue" and not node.service for node in design.nodes):
        ops = _requests(design) * 2
        lines.append(_line("Cola", "Service Bus Basic, enviar y recibir", ops / 1_000_000 * price["sb_per_million_ops"]))
    for node in design.nodes:
        if node.type not in {"lb", "router"} or node.service:
            continue
        lines.append(_line(node.name, "Application Gateway Standard v2, fijo", price["appgw_hour"] * HOURS))
    for node in design.nodes:
        if node.type != "gateway" or node.service:
            continue
        usd = price["apim_hour"] * HOURS + _requests(design) / 10_000 * price["apim_per_10k"]
        lines.append(_line(node.name, "API Management Basic v2", usd))
    return _cloud("azure", price["region"], lines, omitted)


def _unpriced(design: Design, priced: set[str]) -> list[str]:
    omitted = []
    if any(node.type == "cdn" for node in design.nodes):
        omitted.append("cdn")
    if any(node.type == "index" for node in design.nodes):
        omitted.append("index")
    for node in design.nodes:
        if node.service and node.service not in priced and node.service not in omitted:
            omitted.append(node.service)
    return omitted


def _cloud(cloud: str, region: str, lines: list[dict], omitted: list[str]) -> dict:
    return {
        "id": cloud,
        "region": region,
        "total_usd": _money(sum(line["usd"] for line in lines)),
        "lines": lines,
        "omitted": omitted,
    }


def estimate(design: Design) -> dict:
    design = apply_services(design.model_copy(deep=True))
    catalog = _catalog()
    return {
        "read_on": catalog["read_on"],
        "hours_per_month": catalog["hours_per_month"],
        "clouds": [_aws(design, catalog), _google(design, catalog), _azure(design, catalog)],
    }
