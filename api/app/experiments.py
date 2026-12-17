"""Ensayos sobre un diseño quieto: rampa, barrido, comparación y objetivo.

Un escalón se considera sano cuando el error no pasa de 0,05 y ningún componente
llega a la marca de cuello (utilización 0,5). La misma entrada repite el mismo
quiebre porque el asentamiento no usa azar.
"""

from __future__ import annotations

from app.engine import step
from app.schemas import Design

ERROR_LIMIT = 0.05
SETTLE_TICKS = 30
DT = 0.2


def settle(design: Design, ticks: int = SETTLE_TICKS) -> dict:
    state: dict = {}
    snap = None
    for _ in range(ticks):
        snap = step(design, state, DT)
        state = snap["state"]
    return snap


def healthy(snap: dict) -> bool:
    global_ = snap["global"]
    return global_["bottleneck"] is None and global_["error_rate"] <= ERROR_LIMIT


def _point(rps: float, snap: dict) -> dict:
    global_ = snap["global"]
    return {
        "rps": round(float(rps), 4),
        "p50_ms": global_["p50_ms"],
        "p95_ms": global_["p95_ms"],
        "error_rate": global_["error_rate"],
        "bottleneck": global_["bottleneck"],
        "bottleneck_id": global_["bottleneck_id"],
        "healthy": healthy(snap),
    }


def _tightest(design: Design) -> float:
    caps = [
        max(1.0, node.config.capacity_rps) * max(1, node.config.replicas)
        for node in design.nodes
        if node.type != "traffic"
    ]
    return min(caps) if caps else 40.0


def ramp(design: Design, steps: int = 12) -> dict:
    width = max(1.0, _tightest(design) / 4)
    last_healthy = None
    breaking = None
    trail = []
    for index in range(1, steps + 1):
        rps = round(width * index, 4)
        trial = design.model_copy(deep=True)
        trial.workload.rps = rps
        point = _point(rps, settle(trial))
        trail.append(point)
        if point["healthy"]:
            last_healthy = point
        elif breaking is None:
            breaking = point
            break
    return {"steps": trail, "break": breaking, "last_healthy": last_healthy}


def _apply_knob(design: Design, knob: str, value: float, target_id: str) -> None:
    if knob == "rps":
        design.workload.rps = value
        return
    if knob == "timeout":
        for edge in design.edges:
            if edge.id == target_id or not target_id:
                edge.timeout_ms = value
        return
    for node in design.nodes:
        if node.id != target_id:
            continue
        if knob == "hit_rate":
            node.config.hit_rate = value
        elif knob == "replicas":
            node.config.replicas = max(1, int(round(value)))
        elif knob == "latency":
            node.config.latency_ms = value
        elif knob == "capacity":
            node.config.capacity_rps = value


def sweep(design: Design, knob: str, start: float, end: float, step_size: float, target_id: str = "") -> dict:
    if step_size == 0:
        raise ValueError("step")
    values: list[float] = []
    cursor = start
    guard = 0
    while (step_size > 0 and cursor <= end + 1e-9) or (step_size < 0 and cursor >= end - 1e-9):
        values.append(round(cursor, 4))
        cursor += step_size
        guard += 1
        if guard > 40:
            break
    points = []
    first_unhealthy = None
    for value in values:
        trial = design.model_copy(deep=True)
        _apply_knob(trial, knob, value, target_id)
        snap = settle(trial)
        point = _point(trial.workload.rps, snap)
        point["value"] = value
        points.append(point)
        if not point["healthy"] and first_unhealthy is None:
            first_unhealthy = point
    return {"knob": knob, "target_id": target_id, "points": points, "first_unhealthy": first_unhealthy}


def _fingerprint(design: Design) -> dict:
    return {
        "rps": design.workload.rps,
        "read_ratio": design.workload.read_ratio,
        "nodes": {
            node.id: {
                "name": node.name,
                "replicas": node.config.replicas,
                "capacity_rps": node.config.capacity_rps,
                "latency_ms": node.config.latency_ms,
                "hit_rate": node.config.hit_rate,
                "rate_limit_rps": node.config.rate_limit_rps,
                "fault": node.fault.mode,
            }
            for node in design.nodes
        },
        "edges": {
            edge.id: {
                "retries": edge.retries,
                "timeout_ms": edge.timeout_ms,
                "retry_budget_rps": edge.retry_budget_rps,
            }
            for edge in design.edges
        },
    }


def _diff_maps(before: dict, after: dict, prefix: str) -> list[str]:
    changed = []
    keys = set(before) | set(after)
    for key in sorted(keys):
        if before.get(key) != after.get(key):
            changed.append(f"{prefix}{key}")
    return changed


def compare(before: Design, before_snap: dict, after: Design, after_snap: dict) -> dict:
    left = _fingerprint(before)
    right = _fingerprint(after)
    inputs = []
    if left["rps"] != right["rps"] or left["read_ratio"] != right["read_ratio"]:
        inputs.append("workload")
    for node_id in sorted(set(left["nodes"]) | set(right["nodes"])):
        if left["nodes"].get(node_id) != right["nodes"].get(node_id):
            name = right["nodes"].get(node_id, left["nodes"].get(node_id, {})).get("name", node_id)
            inputs.append(name)
    for edge_id in sorted(set(left["edges"]) | set(right["edges"])):
        if left["edges"].get(edge_id) != right["edges"].get(edge_id):
            inputs.append(edge_id)
    results = []
    for key in ("p50_ms", "p95_ms", "error_rate", "bottleneck"):
        if before_snap["global"][key] != after_snap["global"][key]:
            results.append(key)
    return {
        "inputs": inputs,
        "results": results,
        "before": _point(before.workload.rps, before_snap),
        "after": _point(after.workload.rps, after_snap),
    }


def phase_at(design: Design, time_s: float) -> str | None:
    if not design.schedules:
        return None
    active = False
    end = 0.0
    for item in design.schedules:
        start = max(0.0, float(item.start_s))
        duration = max(0.0, float(item.duration_s))
        end = max(end, start + duration)
        if duration > 0 and start <= time_s < start + duration:
            active = True
    if active:
        return "broken"
    if time_s >= end:
        return "back"
    return "healthy"


def verdict(design: Design, snap: dict) -> dict:
    objective = design.objective
    if objective is None or (objective.max_p95_ms is None and objective.max_error is None):
        return {"set": False, "pass": None, "reasons": [], "phase": phase_at(design, float(snap.get("schedule", {}).get("time_s") or 0))}
    global_ = snap["global"]
    reasons = []
    if objective.max_p95_ms is not None and global_["p95_ms"] > objective.max_p95_ms:
        reasons.append("p95")
    if objective.max_error is not None and global_["error_rate"] > objective.max_error:
        reasons.append("error")
    return {
        "set": True,
        "pass": not reasons,
        "reasons": reasons,
        "bottleneck": global_["bottleneck"],
        "phase": phase_at(design, float(snap.get("schedule", {}).get("time_s") or 0)),
        "p95_ms": global_["p95_ms"],
        "error_rate": global_["error_rate"],
    }
