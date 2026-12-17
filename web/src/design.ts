import type { ArchEdge, ArchNode, DesignPayload, EdgeData, Fix, Kind, KindInfo, NodeConfig, Objective, Schedule, Workload } from "./types";
import { EMPTY_FAULT } from "./types";

export function fillConfig(config: Partial<NodeConfig> | undefined): NodeConfig {
  return {
    replicas: 1,
    capacity_rps: 1,
    latency_ms: 0,
    max_queue: 1,
    hit_rate: 0,
    rate_limit_rps: 0,
    write_latency_ms: 0,
    write_capacity_factor: 1,
    timeout_ms: 800,
    ttft_ms: 0,
    token_ms: 0,
    context_tokens: 0,
    plan_steps: 1,
    turns: 1,
    max_turns: 1,
    easy_ratio: 1,
    prefix_bias: 0,
    ...config,
  };
}

function fillEdge(edge: DesignPayload["edges"][number]): EdgeData {
  return {
    reads: edge.reads,
    writes: edge.writes,
    retries: edge.retries,
    circuit_breaker: edge.circuit_breaker,
    timeout_ms: edge.timeout_ms ?? 0,
    retry_budget_rps: edge.retry_budget_rps ?? 0,
    retry_backoff: edge.retry_backoff ?? 1,
  };
}

export function fromDesign(design: DesignPayload): { nodes: ArchNode[]; edges: ArchEdge[] } {
  return {
    nodes: design.nodes.map((node) => ({
      id: node.id,
      type: "arch",
      position: { x: node.x, y: node.y },
      initialWidth: 196,
      initialHeight: 96,
      data: {
        kind: node.type,
        name: node.name,
        config: fillConfig(node.config),
        fault: node.fault ?? { ...EMPTY_FAULT },
        service: node.service ?? "",
        serviceConfig: { ...(node.service_config ?? {}) },
      },
    })),
    edges: design.edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: "arch",
      data: fillEdge(edge),
    })),
  };
}

export function toDesign(
  name: string,
  nodes: ArchNode[],
  edges: ArchEdge[],
  workload: Workload,
  story: string,
  fix: Fix | null,
  schedules: Schedule[] = [],
  objective: Objective | null = null,
  family = "",
): DesignPayload {
  return {
    name: name.trim() || "Sin nombre",
    family,
    nodes: nodes.map((node) => ({
      id: node.id,
      type: node.data.kind,
      name: node.data.name,
      x: node.position.x,
      y: node.position.y,
      config: node.data.config,
      fault: node.data.fault,
      service: node.data.service ?? "",
      service_config: { ...(node.data.serviceConfig ?? {}) },
    })),
    edges: edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      reads: edge.data?.reads ?? true,
      writes: edge.data?.writes ?? true,
      retries: edge.data?.retries ?? 0,
      circuit_breaker: edge.data?.circuit_breaker ?? false,
      timeout_ms: edge.data?.timeout_ms ?? 0,
      retry_budget_rps: edge.data?.retry_budget_rps ?? 0,
      retry_backoff: edge.data?.retry_backoff ?? 1,
    })),
    workload,
    story,
    fix,
    schedules,
    objective,
  };
}

export function edgeDefaults(source?: Kind, target?: Kind): EdgeData {
  const readOnly = target === "cache" || target === "cdn" || source === "cache" || source === "cdn";
  return {
    reads: true,
    writes: !readOnly,
    retries: 0,
    circuit_breaker: false,
    timeout_ms: 0,
    retry_budget_rps: 0,
    retry_backoff: 1,
  };
}

export function makeNode(kind: KindInfo, index: number, nodes: ArchNode[]): ArchNode {
  const count = nodes.filter((node) => node.data.kind === kind.type).length;
  const right = nodes.reduce((max, node) => Math.max(max, node.position.x), -220);
  return {
    id: `${kind.type}-${Math.random().toString(36).slice(2, 7)}`,
    type: "arch",
    position: { x: right + 260, y: 150 + (index % 3) * 36 },
    initialWidth: 196,
    initialHeight: 96,
    data: {
      kind: kind.type,
      name: count ? `${kind.label} ${count + 1}` : kind.label,
      config: fillConfig(kind.defaults),
      fault: { ...EMPTY_FAULT },
    },
  };
}

function cloneGraph(nodes: ArchNode[], edges: ArchEdge[]) {
  return {
    nodes: nodes.map((node) => ({
      ...node,
      data: {
        ...node.data,
        config: { ...node.data.config },
        fault: { ...node.data.fault },
      },
    })),
    edges: edges.map((edge) => ({
      ...edge,
      data: { ...(edge.data as EdgeData) },
    })),
  };
}

export function applyLocalFix(nodes: ArchNode[], edges: ArchEdge[], workload: Workload, fix: Fix) {
  const graph = cloneGraph(nodes, edges);
  const nextWorkload = { ...workload, ...fix.workload };
  for (const node of graph.nodes) {
    const patch = fix.nodes?.[node.id];
    if (!patch) continue;
    node.data.config = { ...node.data.config, ...patch.config };
    node.data.fault = { ...node.data.fault, ...patch.fault };
  }
  for (const edge of graph.edges) {
    const patch = fix.edges?.[edge.id];
    if (!patch || !edge.data) continue;
    edge.data = { ...edge.data, ...patch };
  }
  return { ...graph, workload: nextWorkload };
}

export function breakDesign(
  nodes: ArchNode[],
  edges: ArchEdge[],
  workload: Workload,
  story: { cold: string; external: string; replica: string; slow: string },
) {
  const graph = cloneGraph(nodes, edges);
  const cache = graph.nodes.find((node) => node.data.kind === "cache" || node.data.kind === "cdn");
  if (cache) {
    for (const node of graph.nodes) {
      if (node.data.kind === "cache" || node.data.kind === "cdn") node.data.config.hit_rate = 0;
    }
    return {
      ...graph,
      workload: { ...workload, rps: Math.max(workload.rps, 420) },
      story: story.cold,
    };
  }
  const external = graph.nodes.find((node) => node.data.kind === "external");
  if (external) {
    external.data.fault = { ...external.data.fault, mode: "slow", slow_factor: 5 };
    for (const edge of graph.edges) {
      if (edge.target === external.id && edge.data) {
        edge.data.retries = 3;
        edge.data.circuit_breaker = false;
      }
    }
    return {
      ...graph,
      workload: { ...workload, rps: Math.max(workload.rps, 120) },
      story: story.external,
    };
  }
  const app = graph.nodes.find((node) => node.data.kind === "app" && node.data.config.replicas >= 2);
  if (app) {
    app.data.fault = { ...app.data.fault, mode: "degraded", replicas_killed: 1 };
    const cap = app.data.config.capacity_rps * app.data.config.replicas;
    return {
      ...graph,
      workload: { ...workload, rps: Math.max(workload.rps, Math.round(cap * 0.85)) },
      story: story.replica,
    };
  }
  const victim = graph.nodes.find((node) => node.data.kind === "db") ?? graph.nodes.find((node) => node.data.kind === "app");
  if (victim) victim.data.fault = { ...victim.data.fault, mode: "slow", slow_factor: 6 };
  return {
    ...graph,
    workload: { ...workload, rps: Math.max(150, Math.round(workload.rps * 3)) },
    story: story.slow,
  };
}
