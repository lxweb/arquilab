import type { Edge, Node } from "@xyflow/react";

export type Kind =
  | "traffic"
  | "cdn"
  | "lb"
  | "gateway"
  | "app"
  | "cache"
  | "db"
  | "queue"
  | "worker"
  | "external"
  | "model"
  | "index"
  | "agent"
  | "router"
  | "predictor";

export type FaultMode = "ok" | "down" | "slow" | "degraded";
export type LiveStatus = "ok" | "busy" | "hot" | "down" | "idle";

export type NodeConfig = {
  replicas: number;
  capacity_rps: number;
  latency_ms: number;
  max_queue: number;
  hit_rate: number;
  rate_limit_rps: number;
  write_latency_ms: number;
  write_capacity_factor: number;
  timeout_ms: number;
  ttft_ms: number;
  token_ms: number;
  context_tokens: number;
  plan_steps: number;
  turns: number;
  max_turns: number;
  easy_ratio: number;
  prefix_bias: number;
};

export type Fault = {
  mode: FaultMode;
  slow_factor: number;
  replicas_killed: number;
};

export type Live = {
  arrival_rps: number;
  throughput_rps: number;
  error_rate: number;
  utilization: number;
  p50_ms: number;
  p95_ms: number;
  queue: number;
  status: LiveStatus;
  rejected_rps: number;
  fresh?: number;
};

export type ArchData = {
  kind: Kind;
  name: string;
  config: NodeConfig;
  fault: Fault;
  service?: string;
  serviceConfig?: Record<string, string | number>;
};

export type EdgeData = {
  reads: boolean;
  writes: boolean;
  retries: number;
  circuit_breaker: boolean;
  timeout_ms: number;
  retry_budget_rps: number;
  retry_backoff: number;
};

export type ArchNode = Node<ArchData, "arch">;
export type ArchEdge = Edge<EdgeData, "arch">;

export type Workload = {
  rps: number;
  read_ratio: number;
};

export type Fix = {
  summary: string;
  workload: Partial<Workload>;
  nodes: Record<string, { config?: Partial<NodeConfig>; fault?: Partial<Fault> }>;
  edges: Record<string, Partial<EdgeData>>;
};

export type Objective = {
  max_p95_ms: number | null;
  max_error: number | null;
};

export type Schedule = {
  id: string;
  target: "node" | "edge";
  target_id: string;
  kind: "down" | "slow" | "degraded" | "latency";
  start_s: number;
  duration_s: number;
  slow_factor: number;
  replicas_killed: number;
  extra_latency_ms: number;
};

export type DesignPayload = {
  id?: string | null;
  slug?: string | null;
  name: string;
  nodes: Array<{
    id: string;
    type: Kind;
    name: string;
    x: number;
    y: number;
    config: NodeConfig;
    fault: Fault;
    service?: string;
    service_config?: Record<string, string | number>;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    reads: boolean;
    writes: boolean;
    retries: number;
    circuit_breaker: boolean;
    timeout_ms: number;
    retry_budget_rps?: number;
    retry_backoff?: number;
  }>;
  workload: Workload;
  story: string;
  fix: Fix | null;
  schedules?: Schedule[];
  objective?: Objective | null;
  family?: string;
  updated_at?: string | null;
};

export type KindInfo = {
  type: Kind;
  label: string;
  blurb: string;
  defaults: NodeConfig;
};

export type StudyStatus = "new" | "started" | "resolved";

export type HomeResume = {
  kind: "study" | "project" | "base";
  ref: string;
  name: string;
};

export type ProjectRun = {
  bottleneck: string | null;
  error_rate: number;
  p95_ms: number;
  updated_at: string;
};

export type HomeProject = {
  id: string;
  name: string;
  updated_at: string | null;
  run: ProjectRun | null;
};

export type HomePayload = {
  resume: HomeResume | null;
  study: Array<{ slug: string; name: string; status: StudyStatus }>;
  projects: HomeProject[];
};

export type Origin = {
  kind: "study" | "project" | "base" | "draft";
  ref: string | null;
};

export type SimState = {
  q?: Record<string, number>;
  backlog?: Record<string, number>;
  prev_error?: Record<string, number>;
  breakers?: Record<string, { open?: boolean; hold?: number; calm?: number }>;
};

export type Snapshot = {
  state: SimState;
  nodes: Record<string, Live>;
  edges: Record<string, { rps: number; amplification?: number }>;
  global: {
    offered_rps: number;
    success_rps: number;
    error_rate: number;
    p50_ms: number;
    p95_ms: number;
    read_p50_ms: number;
    write_p50_ms: number;
    bottleneck: string | null;
    bottleneck_id: string | null;
  };
  model_note: string;
  verdict?: {
    set: boolean;
    pass: boolean | null;
    reasons: string[];
    phase: string | null;
    bottleneck?: string | null;
    p95_ms?: number;
    error_rate?: number;
  };
  schedule?: {
    time_s: number;
    active: Array<{ id: string; target_id: string; target_name: string; kind: string }>;
    overlaps: Array<{ target_id: string; target_name: string; winner: string; loser: string }>;
  };
};

export const EMPTY_FAULT: Fault = { mode: "ok", slow_factor: 4, replicas_killed: 1 };
