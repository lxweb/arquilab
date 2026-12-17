"""Simulador de arquitectura por ticks.

Modelo de colas fluido (no mide servidores reales):

- Cada componente tiene réplicas, capacidad en req/s y latencia media (p50 en vacío).
- Si la llegada supera la capacidad, crece una cola y después se descartan requests.
- CDN y caché absorben lecturas según el hit rate. La primera salida es el camino de miss.
- El balanceador reparte cada request a una sola salida sana.
- El resto de las salidas son llamadas: cada una recibe el mismo tráfico y la latencia se suma.
- Una cola acepta y responde; los workers drenan el backlog. El cliente no espera al worker.
- Los reintentos de un cable multiplican la carga del tick siguiente según el error anterior. Un presupuesto corta esa carga extra.
- Un modelo suma el tiempo al primer token y el tiempo por token. Un índice no absorbe: el miss solo alarga y marca el contexto. Un agente repite la llamada hasta su tope. Un router parte fácil y difícil. Un predictor alarga según los pasos del plan.
- El circuit breaker, si el destino falló, deja pasar solo una sonda y el resto falla rápido.
- Un timeout en el cable acota la espera de quien llama. El destino sigue con el trabajo ya aceptado.
- Una falla programada vale entre su inicio y su fin. Si dos se pisan, gana la más severa.
"""

from __future__ import annotations

from typing import Any

from app.aws_services import apply_services
from app.schemas import Design, DesignEdge, DesignNode, FaultModel

OPS = ("read", "write")
MODEL_NOTE = (
    "Números modelados con colas y capacidad configurada. "
    "No son mediciones de un sistema real."
)


def step(design: Design, state: dict[str, Any] | None, dt: float) -> dict[str, Any]:
    dt = min(2.0, max(0.05, float(dt or 0.2)))
    design = _sanitize(design)
    st = _copy_state(state)
    nodes = {n.id: n for n in design.nodes}
    now = round(float(st.get("time") or 0.0) + dt, 4)
    st["time"] = now
    faults, edge_extra, schedule_view = _scheduled(design, now)
    outgoing: dict[str, list[DesignEdge]] = {n.id: [] for n in design.nodes}
    for edge in design.edges:
        outgoing[edge.source].append(edge)

    arrivals, edge_rps, shed = _route(design, nodes, faults, outgoing, st)
    drain = _charge_workers(design, nodes, faults, outgoing, arrivals, edge_rps, st, dt)
    metrics = {
        node.id: _serve(node, arrivals[node.id], shed.get(node.id, 0.0), st, dt, faults[node.id], drain.get(node.id))
        for node in design.nodes
    }
    _flag_dead_ends(design, nodes, faults, outgoing, arrivals, metrics)
    e2e = _end_to_end(design, nodes, faults, outgoing, metrics, st, edge_extra)
    _paint_clients(design, metrics, e2e)
    _update_memory(design, metrics, st)
    for node in design.nodes:
        if node.type == "index":
            metrics[node.id]["fresh"] = 0.0 if _dead(node, faults[node.id]) else _hit(node)

    bottleneck_id, bottleneck = _bottleneck(design, metrics)
    node_view = {nid: _public_node(m) for nid, m in metrics.items()}
    return {
        "state": st,
        "nodes": node_view,
        "edges": {
            eid: {
                "rps": _r4(rps),
                "amplification": _r4(st.get("retry_meta", {}).get(eid, {}).get("amplification", 1)),
            }
            for eid, rps in edge_rps.items()
        },
        "global": {
            "offered_rps": _r4(e2e["offered_rps"]),
            "success_rps": _r4(e2e["success_rps"]),
            "error_rate": _r4(e2e["error_rate"]),
            "p50_ms": _r4(e2e["p50_ms"]),
            "p95_ms": _r4(e2e["p95_ms"]),
            "read_p50_ms": _r4(e2e["read_p50_ms"]),
            "write_p50_ms": _r4(e2e["write_p50_ms"]),
            "bottleneck": bottleneck,
            "bottleneck_id": bottleneck_id,
        },
        "model_note": MODEL_NOTE,
        "schedule": schedule_view,
    }


def _sanitize(design: Design) -> Design:
    design = design.model_copy(deep=True)
    ids = {n.id for n in design.nodes}
    design.edges = [
        e for e in design.edges if e.source in ids and e.target in ids and e.source != e.target
    ]
    design.workload.rps = max(0.0, float(design.workload.rps))
    design.workload.read_ratio = min(1.0, max(0.0, float(design.workload.read_ratio)))
    apply_services(design)
    return design


def _copy_state(state: dict[str, Any] | None) -> dict[str, Any]:
    raw = state or {}
    return {
        "q": {k: float(v) for k, v in dict(raw.get("q") or {}).items()},
        "backlog": {k: float(v) for k, v in dict(raw.get("backlog") or {}).items()},
        "prev_error": {k: float(v) for k, v in dict(raw.get("prev_error") or {}).items()},
        "breakers": {k: dict(v) for k, v in dict(raw.get("breakers") or {}).items()},
        "time": float(raw.get("time") or 0.0),
    }


def _healthy(node: DesignNode, fault: FaultModel) -> int:
    if node.type == "traffic":
        return 1
    count = max(0, int(node.config.replicas))
    if fault.mode == "down":
        return 0
    if fault.mode == "degraded":
        return max(0, count - max(0, int(fault.replicas_killed)))
    return count


def _scheduled(design: Design, now: float):
    """Static faults stay. A schedule applies only inside its window. The harsher one wins."""
    faults: dict[str, FaultModel] = {}
    active: list[dict[str, str]] = []
    overlaps: list[dict[str, str]] = []
    names = {node.id: node.name for node in design.nodes}

    def claim_note(target_id: str, winner: FaultModel, loser: FaultModel) -> None:
        if _severity(loser)[0] <= 0 or _severity(loser) >= _severity(winner):
            return
        overlaps.append(
            {
                "target_id": target_id,
                "target_name": names.get(target_id, target_id),
                "winner": winner.mode,
                "loser": loser.mode,
            }
        )

    for node in design.nodes:
        claims: list[tuple[str, FaultModel]] = []
        if node.fault.mode != "ok":
            claims.append(("fixed", node.fault))
        for item in design.schedules:
            if item.target != "node" or item.target_id != node.id or item.kind == "latency":
                continue
            if not _open_window(item.start_s, item.duration_s, now):
                continue
            claims.append(
                (
                    item.id,
                    FaultModel(mode=item.kind, slow_factor=item.slow_factor, replicas_killed=item.replicas_killed),
                )
            )
            active.append({"id": item.id, "target_id": node.id, "target_name": node.name, "kind": item.kind})
        if not claims:
            faults[node.id] = node.fault
            continue
        winner = max(claims, key=lambda pair: _severity(pair[1]))
        faults[node.id] = winner[1]
        for _, fault in claims:
            claim_note(node.id, winner[1], fault)

    edge_extra: dict[str, float] = {}
    grouped: dict[str, list] = {}
    edge_names = {
        edge.id: f"{names.get(edge.source, edge.source)} → {names.get(edge.target, edge.target)}"
        for edge in design.edges
    }
    for item in design.schedules:
        if item.target != "edge" or item.kind != "latency":
            continue
        if not _open_window(item.start_s, item.duration_s, now):
            continue
        grouped.setdefault(item.target_id, []).append(item)
        active.append(
            {
                "id": item.id,
                "target_id": item.target_id,
                "target_name": edge_names.get(item.target_id, item.target_id),
                "kind": "latency",
            }
        )
    for edge_id, group in grouped.items():
        winner = max(group, key=lambda item: float(item.extra_latency_ms))
        edge_extra[edge_id] = max(0.0, float(winner.extra_latency_ms))
        for item in group:
            if item.id == winner.id or float(item.extra_latency_ms) >= float(winner.extra_latency_ms):
                continue
            overlaps.append(
                {
                    "target_id": edge_id,
                    "target_name": edge_names.get(edge_id, edge_id),
                    "winner": "latency",
                    "loser": "latency",
                }
            )
    return faults, edge_extra, {"time_s": now, "active": active, "overlaps": overlaps}


def _open_window(start_s: float, duration_s: float, now: float) -> bool:
    start = max(0.0, float(start_s))
    duration = max(0.0, float(duration_s))
    return duration > 0 and start <= now < start + duration


def _severity(fault: FaultModel) -> tuple[int, float]:
    if fault.mode == "down":
        return (4, 1)
    if fault.mode == "degraded":
        return (3, float(fault.replicas_killed))
    if fault.mode == "slow":
        return (2, float(fault.slow_factor))
    return (0, 0)


def _dead(node: DesignNode, fault: FaultModel) -> bool:
    return node.type != "traffic" and _healthy(node, fault) <= 0


def _capacity(node: DesignNode, op: str, fault: FaultModel) -> float:
    healthy = _healthy(node, fault)
    cap = max(0.0, float(node.config.capacity_rps)) * healthy
    if node.type == "db" and op == "write":
        cap *= min(1.0, max(0.05, float(node.config.write_capacity_factor)))
    if fault.mode == "slow" and healthy > 0:
        cap /= min(20.0, max(1.0, float(fault.slow_factor)))
    return cap


def _latency(node: DesignNode, op: str, fault: FaultModel) -> float:
    if node.type == "db" and op == "write":
        base = float(node.config.write_latency_ms)
    elif node.type == "model":
        base = float(node.config.latency_ms) + float(node.config.ttft_ms) + float(node.config.token_ms) * float(node.config.context_tokens)
    elif node.type == "predictor":
        base = float(node.config.latency_ms) * max(1, int(node.config.plan_steps))
    elif node.type == "index":
        hit = 0.0 if fault.mode == "down" else _hit(node)
        base = float(node.config.latency_ms) * (hit + 4 * (1 - hit))
    else:
        base = float(node.config.latency_ms)
    base = max(0.0, base)
    if fault.mode == "slow" and _healthy(node, fault) > 0:
        base *= min(20.0, max(1.0, float(fault.slow_factor)))
    return base


def _hit(node: DesignNode) -> float:
    return min(1.0, max(0.0, float(node.config.hit_rate)))


def _route(design, nodes, faults, outgoing, st):
    arrivals = {n.id: {"read": 0.0, "write": 0.0} for n in design.nodes}
    edge_rps: dict[str, float] = {}
    shed: dict[str, float] = {}

    def breaker_open(edge: DesignEdge) -> bool:
        return bool(st["breakers"].get(edge.id, {}).get("open")) and edge.circuit_breaker

    def scale(edge: DesignEdge, read_rps: float, write_rps: float) -> tuple[float, float]:
        if breaker_open(edge):
            return read_rps * 0.05, write_rps * 0.05
        retries = min(5, max(0, int(edge.retries)))
        read_err = st["prev_error"].get(f"{edge.target}:read", 0.0)
        write_err = st["prev_error"].get(f"{edge.target}:write", 0.0)
        raw_extra = read_rps * retries * read_err + write_rps * retries * write_err
        budget = max(0.0, float(edge.retry_budget_rps or 0))
        allowed = float(retries)
        if budget > 0 and raw_extra > budget > 0:
            allowed = retries * (budget / raw_extra)
            raw_extra = budget
        base = read_rps + write_rps
        st.setdefault("retry_meta", {})[edge.id] = {
            "allowed": allowed,
            "amplification": ((base + raw_extra) / base) if base > 1e-9 else 1.0,
        }
        return read_rps * (1 + allowed * read_err), write_rps * (1 + allowed * write_err)

    def visit(nid: str, read_rps: float, write_rps: float, seen: set[str]) -> None:
        if nid in seen or nid not in nodes:
            return
        if read_rps + write_rps <= 1e-9:
            return
        seen = seen | {nid}
        node = nodes[nid]
        fault = faults[nid]
        outs = outgoing[nid]

        if node.type == "gateway":
            if _dead(node, fault):
                shed[nid] = shed.get(nid, 0.0) + read_rps + write_rps
                return
            replicas = max(1, int(node.config.replicas))
            limit = max(0.0, float(node.config.rate_limit_rps)) * (_healthy(node, fault) / replicas)
            total = read_rps + write_rps
            if total > limit:
                keep = limit / total if total else 0.0
                shed[nid] = shed.get(nid, 0.0) + (total - limit)
                read_rps *= keep
                write_rps *= keep
            arrivals[nid]["read"] += read_rps
            arrivals[nid]["write"] += write_rps
            _fan(outs, read_rps, write_rps, seen)
            return

        arrivals[nid]["read"] += read_rps
        arrivals[nid]["write"] += write_rps
        if _dead(node, fault) and node.type != "index":
            return

        if node.type == "traffic":
            if not outs:
                return
            share = 1 / len(outs)
            for edge in outs:
                forwarded_r, forwarded_w = scale(edge, read_rps * share, write_rps * share)
                _forward(edge, forwarded_r, forwarded_w, seen)
            return

        if node.type == "lb":
            healthy = [edge for edge in outs if not _dead(nodes[edge.target], faults[edge.target])]
            if not healthy:
                return
            bias = min(1.0, max(0.0, float(node.config.prefix_bias)))
            for index, edge in enumerate(healthy):
                if bias <= 0 or len(healthy) == 1:
                    share = 1 / len(healthy)
                elif index == 0:
                    share = bias
                else:
                    share = (1 - bias) / (len(healthy) - 1)
                forwarded_r, forwarded_w = scale(edge, read_rps * share, write_rps * share)
                _forward(edge, forwarded_r, forwarded_w, seen)
            return

        if node.type == "router":
            if not outs:
                return
            easy = min(1.0, max(0.0, float(node.config.easy_ratio)))
            if len(outs) == 1:
                easy = 1.0
            forwarded_r, forwarded_w = scale(outs[0], read_rps * easy, write_rps * easy)
            _forward(outs[0], forwarded_r, forwarded_w, seen)
            rest = outs[1:]
            if rest and easy < 1:
                share = (1 - easy) / len(rest)
                for edge in rest:
                    forwarded_r, forwarded_w = scale(edge, read_rps * share, write_rps * share)
                    _forward(edge, forwarded_r, forwarded_w, seen)
            return

        if node.type == "index":
            read_edges = [edge for edge in outs if edge.reads]
            write_edges = [edge for edge in outs if edge.writes]
            if read_edges:
                forwarded_r, _ = scale(read_edges[0], read_rps, 0.0)
                _forward(read_edges[0], forwarded_r, 0.0, seen)
            for edge in write_edges:
                _, forwarded_w = scale(edge, 0.0, write_rps)
                _forward(edge, 0.0, forwarded_w, seen)
            return

        if node.type == "agent":
            turns = max(1, int(node.config.turns))
            cap = max(1, int(node.config.max_turns))
            allowed_turns = min(turns, cap)
            overflow = max(0, turns - cap) / turns
            if overflow > 0:
                shed[nid] = shed.get(nid, 0.0) + (read_rps + write_rps) * overflow
            _fan(outs, read_rps * allowed_turns, write_rps * allowed_turns, seen)
            return

        if node.type == "queue":
            return

        if node.type in ("cdn", "cache"):
            miss = read_rps * (1 - _hit(node))
            read_edges = [edge for edge in outs if edge.reads]
            write_edges = [edge for edge in outs if edge.writes]
            if read_edges:
                forwarded_r, _ = scale(read_edges[0], miss, 0.0)
                _forward(read_edges[0], forwarded_r, 0.0, seen)
            for edge in write_edges:
                _, forwarded_w = scale(edge, 0.0, write_rps)
                _forward(edge, 0.0, forwarded_w, seen)
            return

        _fan(outs, read_rps, write_rps, seen)

    def _fan(outs, read_rps, write_rps, seen):
        for edge in outs:
            read = read_rps if edge.reads else 0.0
            write = write_rps if edge.writes else 0.0
            if read + write <= 0:
                continue
            read, write = scale(edge, read, write)
            _forward(edge, read, write, seen)

    def _forward(edge: DesignEdge, read_rps: float, write_rps: float, seen: set[str]) -> None:
        if read_rps + write_rps <= 1e-9:
            return
        edge_rps[edge.id] = edge_rps.get(edge.id, 0.0) + read_rps + write_rps
        visit(edge.target, read_rps, write_rps, seen)

    sources = [n for n in design.nodes if n.type == "traffic"]
    if not sources:
        pointed = {e.target for e in design.edges}
        sources = [n for n in design.nodes if n.id not in pointed] or list(design.nodes[:1])
    if sources:
        share = 1 / len(sources)
        read = design.workload.rps * design.workload.read_ratio * share
        write = design.workload.rps * (1 - design.workload.read_ratio) * share
        for source in sources:
            visit(source.id, read, write, set())
    return arrivals, edge_rps, shed


def _charge_workers(design, nodes, faults, outgoing, arrivals, edge_rps, st, dt):
    plan: dict[str, dict[str, float]] = {}
    for node in design.nodes:
        if node.type != "queue":
            continue
        outs = outgoing[node.id]
        enq = 0.0 if _dead(node, faults[node.id]) else arrivals[node.id]["read"] + arrivals[node.id]["write"]
        backlog = st["backlog"].get(node.id, 0.0)
        if not outs:
            cap = _capacity(node, "read", faults[node.id])
            plan[node.id] = {"pull": min(cap, backlog / dt + enq) if dt else 0.0, "cap": cap}
            continue
        caps = [_capacity(nodes[e.target], "read", faults[e.target]) for e in outs]
        total_cap = sum(caps)
        available = backlog / dt + enq if dt else enq
        pull = min(total_cap, available) if total_cap > 0 else 0.0
        # cap 0 with consumers means nothing is draining: show the queue as saturated.
        plan[node.id] = {"pull": pull, "cap": total_cap if total_cap > 0 else (1.0 if enq > 0 else 0.0)}
        if total_cap <= 0:
            plan[node.id]["pull"] = 0.0
            if enq > 0:
                plan[node.id]["cap"] = min(enq, 1.0)
        for edge, cap in zip(outs, caps):
            share = pull * (cap / total_cap) if total_cap else 0.0
            if share <= 0:
                continue
            arrivals[edge.target]["read"] += share
            edge_rps[edge.id] = edge_rps.get(edge.id, 0.0) + share
            for downstream in outgoing[edge.target]:
                if downstream.writes:
                    arrivals[downstream.target]["write"] += share
                elif downstream.reads:
                    arrivals[downstream.target]["read"] += share
                else:
                    continue
                edge_rps[downstream.id] = edge_rps.get(downstream.id, 0.0) + share
    return plan


def _serve(node, arrival, shed, st, dt, fault, drain) -> dict[str, Any]:
    if node.type == "traffic":
        read = arrival["read"]
        write = arrival["write"]
        total = read + write
        return _pack(
            arrival_rps=total,
            throughput_rps=total,
            error_rate=0,
            utilization=0,
            p50_ms=0,
            p95_ms=0,
            queue=0,
            status="ok" if total > 0 else "idle",
            rejected_rps=0,
            read_arrival=read,
            write_arrival=write,
            read_error=0,
            write_error=0,
            read_p50=0,
            write_p50=0,
            read_p95=0,
            write_p95=0,
            rejected_ratio=0,
        )

    if node.type == "queue":
        return _serve_queue(node, arrival, st, dt, fault, drain)

    offered_read = arrival["read"]
    offered_write = arrival["write"]
    offered = offered_read + offered_write
    rejected_ratio = 0.0
    if node.type in ("gateway", "agent") and offered + shed > 0:
        rejected_ratio = shed / (offered + shed)

    parts = {}
    for op, rate in (("read", offered_read), ("write", offered_write)):
        parts[op] = _serve_op(node, op, rate, st, dt, fault)

    total_arr = offered_read + offered_write
    throughput = parts["read"]["throughput"] + parts["write"]["throughput"]
    dropped = parts["read"]["dropped_rps"] + parts["write"]["dropped_rps"]
    timeout = max(1.0, float(node.config.timeout_ms))
    if total_arr > 0:
        local_err = dropped / total_arr
        p50 = (parts["read"]["p50"] * offered_read + parts["write"]["p50"] * offered_write) / total_arr
        p95 = (parts["read"]["p95"] * offered_read + parts["write"]["p95"] * offered_write) / total_arr
    elif shed > 0:
        local_err = 1.0
        p50 = timeout
        p95 = timeout
    else:
        local_err = 0.0
        p50 = _latency(node, "read", fault)
        p95 = p50 * 2.2
    error_rate = rejected_ratio + (1 - rejected_ratio) * local_err
    util = max(parts["read"]["util"], parts["write"]["util"])
    queue = parts["read"]["queue"] + parts["write"]["queue"]
    status = _status(node, fault, util, error_rate, total_arr + shed, queue, node.config.max_queue)
    return _pack(
        arrival_rps=total_arr + shed,
        throughput_rps=throughput,
        error_rate=error_rate,
        utilization=util,
        p50_ms=p50,
        p95_ms=p95,
        queue=queue,
        status=status,
        rejected_rps=shed,
        read_arrival=offered_read,
        write_arrival=offered_write,
        read_error=parts["read"]["error"],
        write_error=parts["write"]["error"],
        read_p50=parts["read"]["p50"],
        write_p50=parts["write"]["p50"],
        read_p95=parts["read"]["p95"],
        write_p95=parts["write"]["p95"],
        rejected_ratio=rejected_ratio,
    )


def _serve_op(node, op, arrival_rps, st, dt, fault) -> dict[str, float]:
    cap = _capacity(node, op, fault)
    base = _latency(node, op, fault)
    key = f"{node.id}:{op}"
    queued = st["q"].get(key, 0.0)
    timeout = max(1.0, float(node.config.timeout_ms))
    arrivals_n = max(0.0, arrival_rps) * dt
    if node.type == "index" and cap <= 0:
        return {"throughput": arrival_rps, "dropped_rps": 0, "error": 0, "util": 0, "queue": 0, "p50": base, "p95": base * 2.2}
    if cap <= 0:
        st["q"][key] = 0.0
        if arrival_rps <= 1e-9:
            return {"throughput": 0, "dropped_rps": 0, "error": 0, "util": 0, "queue": 0, "p50": base, "p95": base * 2.2}
        return {
            "throughput": 0,
            "dropped_rps": arrival_rps,
            "error": 1,
            "util": 1,
            "queue": 0,
            "p50": timeout,
            "p95": timeout,
        }
    cap_n = cap * dt
    incoming = queued + arrivals_n
    served = min(incoming, cap_n)
    rest = incoming - served
    limit = max(0.0, float(node.config.max_queue))
    dropped_n = max(0.0, rest - limit)
    rest = min(rest, limit)
    st["q"][key] = rest
    wait = (rest / cap) * 1000
    error = (dropped_n / arrivals_n) if arrivals_n > 1e-9 else 0.0
    return {
        "throughput": served / dt,
        "dropped_rps": dropped_n / dt,
        "error": error,
        "util": arrival_rps / cap,
        "queue": rest,
        "p50": wait + base,
        "p95": wait * 1.4 + base * 2.2,
    }


def _serve_queue(node, arrival, st, dt, fault, drain) -> dict[str, Any]:
    enq = arrival["read"] + arrival["write"]
    plan = drain or {"pull": 0.0, "cap": 0.0}
    cap = plan["cap"] if plan["cap"] > 0 else _capacity(node, "read", fault)
    enqueue_cap = _capacity(node, "read", fault)
    backlog = st["backlog"].get(node.id, 0.0)
    timeout = max(1.0, float(node.config.timeout_ms))
    base = _latency(node, "read", fault)
    room = max(0.0, float(node.config.max_queue) - backlog)
    if _dead(node, fault) or enqueue_cap <= 0:
        accepted_n = 0.0
    else:
        accepted_n = min(enq * dt, room, enqueue_cap * dt)
    rejected_n = max(0.0, enq * dt - accepted_n)
    drained_n = min(backlog + accepted_n, plan["pull"] * dt)
    st["backlog"][node.id] = max(0.0, backlog + accepted_n - drained_n)
    err = (rejected_n / (enq * dt)) if enq > 1e-9 else 0.0
    util = (enq / cap) if cap > 0 else (1.0 if enq > 0 else 0.0)
    if enq <= 1e-9:
        p50, p95 = base, base * 2.2
    else:
        p50 = (1 - err) * base + err * timeout
        p95 = (1 - err) * base * 2.2 + err * timeout
    queue = st["backlog"][node.id]
    status = _status(node, fault, util, err, enq, queue, node.config.max_queue)
    return _pack(
        arrival_rps=enq,
        throughput_rps=drained_n / dt if dt else 0,
        error_rate=err,
        utilization=util,
        p50_ms=p50,
        p95_ms=p95,
        queue=queue,
        status=status,
        rejected_rps=rejected_n / dt if dt else 0,
        read_arrival=arrival["read"],
        write_arrival=arrival["write"],
        read_error=err,
        write_error=err,
        read_p50=p50,
        write_p50=p50,
        read_p95=p95,
        write_p95=p95,
        rejected_ratio=err,
    )


def _status(node, fault, util, error, arrival, queue, max_queue) -> str:
    if _dead(node, fault):
        return "down"
    if arrival <= 1e-6 and queue <= 1e-3:
        return "idle"
    if error >= 0.05 or util >= 1 or (max_queue > 0 and queue >= 0.7 * max_queue):
        return "hot"
    if util >= 0.6 or (max_queue > 0 and queue >= 0.25 * max_queue):
        return "busy"
    return "ok"


def _pack(**values) -> dict[str, Any]:
    return values


def _public_node(metrics: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "arrival_rps",
        "throughput_rps",
        "error_rate",
        "utilization",
        "p50_ms",
        "p95_ms",
        "queue",
        "rejected_rps",
    )
    out = {key: _r4(metrics[key]) for key in keys}
    out["status"] = metrics["status"]
    if "fresh" in metrics:
        out["fresh"] = _r4(metrics["fresh"])
    return out


def _end_to_end(design, nodes, faults, outgoing, metrics, st, edge_extra) -> dict[str, float]:
    offered = design.workload.rps
    sources = [n for n in design.nodes if n.type == "traffic"]
    if not sources:
        pointed = {e.target for e in design.edges}
        sources = [n for n in design.nodes if n.id not in pointed] or list(design.nodes[:1])

    def cost(nid: str, read_w: float, write_w: float, seen: set[str]) -> tuple[float, float, float]:
        if nid in seen or nid not in nodes or read_w + write_w <= 1e-9:
            return 0.0, 0.0, 0.0
        seen = seen | {nid}
        node = nodes[nid]
        fault = faults[nid]
        metric = metrics[nid]
        if _dead(node, fault):
            timeout = max(1.0, float(node.config.timeout_ms))
            return timeout, timeout, 1.0
        if node.type == "traffic":
            return _split_cost(outgoing[nid], read_w, write_w, seen, (0.0, 0.0, 0.0))
        if node.type == "queue":
            return _local(metric, read_w, write_w)
        if node.type == "lb":
            healthy = [
                edge
                for edge in outgoing[nid]
                if not _dead(nodes[edge.target], faults[edge.target])
            ]
            if not healthy:
                timeout = max(1.0, float(node.config.timeout_ms))
                return timeout, timeout, 1.0
            return _split_cost(healthy, read_w, write_w, seen, _local(metric, read_w, write_w))
        if node.type == "gateway":
            accepted = _sequence(node, outgoing[nid], read_w, write_w, seen, metric)
            rej = metric["rejected_ratio"]
            return (
                rej * 3 + (1 - rej) * accepted[0],
                rej * 8 + (1 - rej) * accepted[1],
                rej + (1 - rej) * accepted[2],
            )
        if node.type in ("cdn", "cache"):
            return _cache_cost(node, outgoing[nid], read_w, write_w, seen, metric)
        return _sequence(node, outgoing[nid], read_w, write_w, seen, metric)

    def edge_cost(edge: DesignEdge, read_w: float, write_w: float, seen: set[str]):
        child = cost(edge.target, read_w, write_w, seen)
        open_breaker = edge.circuit_breaker and bool(st["breakers"].get(edge.id, {}).get("open"))
        added = float(edge_extra.get(edge.id, 0.0))
        if open_breaker:
            return _cap_timeout(
                0.95 * 5 + 0.05 * child[0] + added,
                0.95 * 8 + 0.05 * child[1] + added,
                0.95 + 0.05 * child[2],
                edge.timeout_ms,
            )
        meta = st.get("retry_meta", {}).get(edge.id, {})
        allowed = float(meta.get("allowed", min(5, max(0, int(edge.retries)))))
        backoff = max(1.0, float(edge.retry_backoff or 1))
        stretch = _retry_stretch(allowed, child[2], backoff)
        util = metrics[edge.target]["utilization"] if edge.target in metrics else 0
        if allowed and util < 0.85:
            logical = child[2] ** (1 + allowed)
        else:
            logical = child[2]
        return _cap_timeout(
            child[0] * (1 + stretch) + added,
            child[1] * (1 + stretch) + added,
            logical,
            edge.timeout_ms,
        )

    def _split_cost(edges, read_w, write_w, seen, local):
        if not edges:
            return local
        acc = [edge_cost(edge, read_w, write_w, seen) for edge in edges]
        n = len(acc)
        child = (sum(c[0] for c in acc) / n, sum(c[1] for c in acc) / n, sum(c[2] for c in acc) / n)
        return _join(local, child)

    def _sequence(node, edges, read_w, write_w, seen, metric):
        local = _local(metric, read_w, write_w)
        p50, p95, survive = local[0], local[1], 1 - local[2]
        for edge in edges:
            read = read_w if edge.reads else 0.0
            write = write_w if edge.writes else 0.0
            if read + write <= 0:
                continue
            child = edge_cost(edge, read, write, seen)
            p50 += child[0]
            p95 += child[1]
            survive *= 1 - child[2]
        return p50, p95, 1 - survive

    def _cache_cost(node, edges, read_w, write_w, seen, metric):
        total = read_w + write_w
        read_share = read_w / total
        write_share = write_w / total
        hit = _hit(node)
        read_edges = [edge for edge in edges if edge.reads]
        write_edges = [edge for edge in edges if edge.writes]
        read_local_err = metric["read_error"]
        write_local_err = metric["write_error"]
        child = (0.0, 0.0, 0.0)
        if read_edges:
            child = edge_cost(read_edges[0], 1.0, 0.0, seen)
        read_p50 = metric["read_p50"] + (1 - hit) * child[0]
        read_p95 = metric["read_p95"] + (1 - hit) * child[1]
        read_ok = (1 - read_local_err) * (hit + (1 - hit) * (1 - child[2]))
        write_p50 = metric["write_p50"]
        write_p95 = metric["write_p95"]
        write_ok = 1 - write_local_err
        for edge in write_edges:
            child_w = edge_cost(edge, 0.0, 1.0, seen)
            write_p50 += child_w[0]
            write_p95 += child_w[1]
            write_ok *= 1 - child_w[2]
        return (
            read_share * read_p50 + write_share * write_p50,
            read_share * read_p95 + write_share * write_p95,
            read_share * (1 - read_ok) + write_share * (1 - write_ok),
        )

    if not sources or offered <= 0:
        return _zeros()
    read_ratio = design.workload.read_ratio

    def average(read_w: float, write_w: float) -> tuple[float, float, float]:
        samples = [cost(source.id, read_w, write_w, set()) for source in sources]
        n = len(samples)
        return (
            sum(item[0] for item in samples) / n,
            sum(item[1] for item in samples) / n,
            sum(item[2] for item in samples) / n,
        )

    read_cost = average(1.0, 0.0) if read_ratio > 0 else (0.0, 0.0, 0.0)
    write_cost = average(0.0, 1.0) if read_ratio < 1 else (0.0, 0.0, 0.0)
    # Several user-nodes share the workload; the shape of one request is the same.
    p50 = read_ratio * read_cost[0] + (1 - read_ratio) * write_cost[0]
    p95 = read_ratio * read_cost[1] + (1 - read_ratio) * write_cost[1]
    error = read_ratio * read_cost[2] + (1 - read_ratio) * write_cost[2]
    error = min(1.0, max(0.0, error))
    return {
        "offered_rps": offered,
        "success_rps": offered * (1 - error),
        "error_rate": error,
        "p50_ms": p50,
        "p95_ms": p95,
        "read_p50_ms": read_cost[0],
        "write_p50_ms": write_cost[0],
    }


def _cap_timeout(p50: float, p95: float, err: float, timeout_ms: float) -> tuple[float, float, float]:
    """0 means the wire has no deadline. A deadline caps the caller and fails what ran long."""
    timeout = float(timeout_ms or 0)
    if timeout <= 0:
        return p50, p95, err
    if p50 >= timeout:
        missed = 1.0
    elif p95 <= timeout:
        missed = 0.0
    else:
        missed = 0.5 * (p95 - timeout) / max(p95 - p50, 1.0)
    err = 1 - (1 - min(1.0, max(0.0, err))) * (1 - min(1.0, max(0.0, missed)))
    return min(p50, timeout), min(max(p95, p50), timeout), min(1.0, err)


def _local(metric, read_w, write_w) -> tuple[float, float, float]:
    total = read_w + write_w
    if total <= 0:
        return 0.0, 0.0, 0.0
    return (
        (metric["read_p50"] * read_w + metric["write_p50"] * write_w) / total,
        (metric["read_p95"] * read_w + metric["write_p95"] * write_w) / total,
        (metric["read_error"] * read_w + metric["write_error"] * write_w) / total,
    )


def _join(local, child) -> tuple[float, float, float]:
    return (
        local[0] + child[0],
        local[1] + child[1],
        1 - (1 - local[2]) * (1 - child[2]),
    )


def _zeros() -> dict[str, float]:
    return {
        "offered_rps": 0,
        "success_rps": 0,
        "error_rate": 0,
        "p50_ms": 0,
        "p95_ms": 0,
        "read_p50_ms": 0,
        "write_p50_ms": 0,
    }


def _flag_dead_ends(design, nodes, faults, outgoing, arrivals, metrics) -> None:
    """A live load balancer with no healthy output fails the request in front of it."""
    for node in design.nodes:
        if node.type != "lb" or _dead(node, faults[node.id]):
            continue
        incoming = arrivals[node.id]["read"] + arrivals[node.id]["write"]
        if incoming <= 1e-9:
            continue
        healthy = [
            edge
            for edge in outgoing[node.id]
            if not _dead(nodes[edge.target], faults[edge.target])
        ]
        if healthy:
            continue
        timeout = max(1.0, float(node.config.timeout_ms))
        metric = metrics[node.id]
        metric["error_rate"] = 1.0
        metric["read_error"] = 1.0
        metric["write_error"] = 1.0
        metric["p50_ms"] = timeout
        metric["p95_ms"] = timeout
        metric["read_p50"] = timeout
        metric["write_p50"] = timeout
        metric["read_p95"] = timeout
        metric["write_p95"] = timeout
        metric["status"] = "hot"
        metric["throughput_rps"] = 0.0


def _paint_clients(design: Design, metrics, e2e) -> None:
    clients = [n for n in design.nodes if n.type == "traffic"] or []
    if not clients:
        return
    share = 1 / len(clients)
    for node in clients:
        metric = metrics[node.id]
        metric["p50_ms"] = e2e["p50_ms"]
        metric["p95_ms"] = e2e["p95_ms"]
        metric["error_rate"] = e2e["error_rate"]
        metric["throughput_rps"] = e2e["success_rps"] * share
        if e2e["offered_rps"] <= 0:
            metric["status"] = "idle"
        elif e2e["error_rate"] >= 0.08 or e2e["p95_ms"] >= 400:
            metric["status"] = "hot"
        elif e2e["error_rate"] >= 0.02 or e2e["p95_ms"] >= 180:
            metric["status"] = "busy"
        else:
            metric["status"] = "ok"


def _update_memory(design: Design, metrics, st) -> None:
    alive = {n.id for n in design.nodes}
    for node in design.nodes:
        metric = metrics[node.id]
        for op, arrival_key, error_key in (
            ("read", "read_arrival", "read_error"),
            ("write", "write_arrival", "write_error"),
        ):
            key = f"{node.id}:{op}"
            if metric[arrival_key] > 1e-6:
                st["prev_error"][key] = float(metric[error_key])
            else:
                st["prev_error"][key] = 0.0
    edge_ids = {e.id for e in design.edges}
    for edge in design.edges:
        if edge.target not in metrics:
            continue
        if not edge.circuit_breaker:
            st["breakers"].pop(edge.id, None)
            continue
        metric = metrics[edge.target]
        errors = []
        if edge.reads:
            errors.append(metric["read_error"])
        if edge.writes:
            errors.append(metric["write_error"])
        err = max(errors) if errors else 0.0
        breaker = st["breakers"].setdefault(edge.id, {"open": False, "hold": 0, "calm": 0})
        if breaker.get("open"):
            if err >= 0.5:
                breaker["hold"] = 8
                breaker["calm"] = 0
            else:
                breaker["hold"] = max(0, int(breaker.get("hold", 0)) - 1)
                if breaker["hold"] == 0 and err < 0.2:
                    breaker["calm"] = int(breaker.get("calm", 0)) + 1
                    if breaker["calm"] >= 3:
                        breaker["open"] = False
                        breaker["calm"] = 0
                else:
                    breaker["calm"] = 0
        elif err >= 0.5:
            breaker["open"] = True
            breaker["hold"] = 8
            breaker["calm"] = 0
    st["breakers"] = {k: v for k, v in st["breakers"].items() if k in edge_ids}
    st["q"] = {k: v for k, v in st["q"].items() if k.split(":")[0] in alive}
    st["backlog"] = {k: v for k, v in st["backlog"].items() if k in alive}
    st["prev_error"] = {k: v for k, v in st["prev_error"].items() if k.split(":")[0] in alive}


def _bottleneck(design: Design, metrics) -> tuple[str | None, str | None]:
    best_id = None
    best_score = 0.0
    for node in design.nodes:
        if node.type == "traffic":
            continue
        metric = metrics[node.id]
        score = metric["utilization"]
        if node.type == "queue" and node.config.max_queue > 0:
            score = max(score, metric["queue"] / node.config.max_queue)
        if metric["arrival_rps"] <= 1e-6 and score < 0.25:
            continue
        if score > best_score:
            best_score = score
            best_id = node.id
    if best_id is None or best_score < 0.5:
        return None, None
    name = next(n.name for n in design.nodes if n.id == best_id)
    return best_id, name


def _retry_stretch(allowed: float, error: float, backoff: float) -> float:
    if allowed <= 0 or error <= 0:
        return 0.0
    whole = int(allowed)
    frac = allowed - whole
    stretch = 0.0
    for step_index in range(1, whole + 1):
        stretch += backoff**step_index
    if frac:
        stretch += frac * (backoff ** (whole + 1))
    return stretch * error


def _r4(value: float) -> float:
    return round(float(value), 4)
