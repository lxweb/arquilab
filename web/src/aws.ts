import type { ArchNode, Kind, NodeConfig } from "./types";
import { EMPTY_FAULT } from "./types";
import { fillConfig } from "./design";

export type AwsConfig = Record<string, string | number>;

export type AwsField =
  | { key: string; kind: "select"; options: { value: string; label: string }[] }
  | { key: string; kind: "number"; min: number; max: number; step: number }
  | { key: string; kind: "range"; min: number; max: number; step: number };

export type AwsPiece = {
  id: string;
  kind: Kind;
  defaults: AwsConfig;
  fields: AwsField[];
};

const RPS_PER_VCPU = 100;
const LAMBDA_MB = 1769;
const LAMBDA_SYNC = 10;

const EC2: Record<string, [number, number, number]> = {
  "t4g.micro": [2, 1, 0.1],
  "t4g.small": [2, 2, 0.2],
  "t4g.medium": [2, 4, 0.2],
  "m7g.medium": [1, 4, 1],
  "m7g.large": [2, 8, 1],
};
const RDS: Record<string, [number, number, number]> = {
  "db.t4g.micro": [2, 1, 0.1],
  "db.t4g.small": [2, 2, 0.2],
  "db.m7g.large": [2, 8, 1],
};
export const FARGATE_GB: Record<string, number[]> = {
  "0.25": [0.5, 1, 2],
  "0.5": [1, 2, 3, 4],
  "1": [2, 3, 4, 5, 6, 7, 8],
  "2": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16],
  "4": [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30],
};

function sizeOptions(table: Record<string, [number, number, number]>, baseline: boolean) {
  return Object.entries(table).map(([id, spec]) => ({
    value: id,
    label: baseline && spec[2] < 1 ? `${id} · ${spec[0]} vCPU · ${spec[1]} GiB · ${Math.round(spec[2] * 100)}%` : `${id} · ${spec[0]} vCPU · ${spec[1]} GiB`,
  }));
}

const instanceTypes = sizeOptions(EC2, true);
const dbClasses = sizeOptions(RDS, true);
const cacheNodes = [
  { value: "cache.t4g.micro", label: "cache.t4g.micro · 0,5 GiB" },
  { value: "cache.t4g.small", label: "cache.t4g.small · 1,37 GiB" },
  { value: "cache.m7g.large", label: "cache.m7g.large · 6,38 GiB" },
];
const vcpuOptions = Object.keys(FARGATE_GB).map((value) => ({ value, label: `${value} vCPU` }));

export const AWS_PIECES: AwsPiece[] = [
  { id: "", kind: "traffic", defaults: {}, fields: [] },
  {
    id: "cloudfront",
    kind: "cdn",
    defaults: { hit_rate: 0.55 },
    fields: [{ key: "hit_rate", kind: "range", min: 0, max: 1, step: 0.01 }],
  },
  { id: "alb", kind: "lb", defaults: {}, fields: [] },
  {
    id: "apigateway",
    kind: "gateway",
    defaults: { rate_rps: 10000 },
    fields: [{ key: "rate_rps", kind: "number", min: 1, max: 10000, step: 1 }],
  },
  {
    id: "ec2",
    kind: "app",
    defaults: { instance_type: "m7g.medium", count: 1, duration_ms: 20 },
    fields: [
      { key: "instance_type", kind: "select", options: instanceTypes },
      { key: "count", kind: "number", min: 1, max: 40, step: 1 },
      { key: "duration_ms", kind: "number", min: 1, max: 5000, step: 1 },
    ],
  },
  {
    id: "lambda",
    kind: "app",
    defaults: { memory_mb: 1769, duration_ms: 20, timeout_s: 3, concurrency: 1 },
    fields: [
      { key: "memory_mb", kind: "number", min: 128, max: 10240, step: 1 },
      { key: "duration_ms", kind: "number", min: 1, max: 1800000, step: 1 },
      { key: "timeout_s", kind: "number", min: 1, max: 1800, step: 1 },
      { key: "concurrency", kind: "number", min: 1, max: 1000, step: 1 },
    ],
  },
  {
    id: "fargate",
    kind: "app",
    defaults: { vcpu: 1, memory_gb: 2, desired: 1, duration_ms: 28 },
    fields: [
      { key: "vcpu", kind: "select", options: vcpuOptions },
      { key: "memory_gb", kind: "select", options: [] },
      { key: "desired", kind: "number", min: 1, max: 40, step: 1 },
      { key: "duration_ms", kind: "number", min: 1, max: 5000, step: 1 },
    ],
  },
  {
    id: "rds",
    kind: "db",
    defaults: { instance_class: "db.m7g.large", storage_gb: 20 },
    fields: [
      { key: "instance_class", kind: "select", options: dbClasses },
      { key: "storage_gb", kind: "number", min: 20, max: 1000, step: 1 },
    ],
  },
  {
    id: "elasticache",
    kind: "cache",
    defaults: { node_type: "cache.t4g.micro", nodes: 1, hit_rate: 0.92 },
    fields: [
      { key: "node_type", kind: "select", options: cacheNodes },
      { key: "nodes", kind: "number", min: 1, max: 20, step: 1 },
      { key: "hit_rate", kind: "range", min: 0, max: 1, step: 0.01 },
    ],
  },
  {
    id: "dynamodb",
    kind: "db",
    defaults: { rcu: 25, wcu: 5, consistency: "strong" },
    fields: [
      { key: "rcu", kind: "number", min: 1, max: 10000, step: 1 },
      { key: "wcu", kind: "number", min: 1, max: 10000, step: 1 },
      {
        key: "consistency",
        kind: "select",
        options: [
          { value: "strong", label: "strong" },
          { value: "eventual", label: "eventual" },
        ],
      },
    ],
  },
  {
    id: "sqs",
    kind: "queue",
    defaults: { queue_type: "standard" },
    fields: [
      {
        key: "queue_type",
        kind: "select",
        options: [
          { value: "standard", label: "standard" },
          { value: "fifo", label: "FIFO" },
        ],
      },
    ],
  },
  {
    id: "bedrock",
    kind: "model",
    defaults: { ttft_ms: 40, token_ms: 2, max_tokens: 64 },
    fields: [
      { key: "ttft_ms", kind: "number", min: 0, max: 5000, step: 1 },
      { key: "token_ms", kind: "number", min: 0, max: 100, step: 0.1 },
      { key: "max_tokens", kind: "number", min: 1, max: 8000, step: 1 },
    ],
  },
  {
    id: "bedrock-kb",
    kind: "index",
    defaults: { hit_rate: 0.2 },
    fields: [{ key: "hit_rate", kind: "range", min: 0, max: 1, step: 0.01 }],
  },
  {
    id: "bedrock-agent",
    kind: "agent",
    defaults: { turns: 4, max_turns: 4 },
    fields: [
      { key: "turns", kind: "number", min: 1, max: 8, step: 1 },
      { key: "max_turns", kind: "number", min: 1, max: 8, step: 1 },
    ],
  },
  { id: "", kind: "external", defaults: {}, fields: [] },
];

export function pieceFields(piece: AwsPiece, cfg: AwsConfig): AwsField[] {
  if (piece.id !== "fargate") return piece.fields;
  const choices = FARGATE_GB[String(cfg.vcpu ?? 1)] ?? FARGATE_GB["1"];
  return piece.fields.map((field) =>
    field.kind === "select" && field.key === "memory_gb"
      ? { ...field, options: choices.map((value) => ({ value: String(value), label: `${value} GB` })) }
      : field,
  );
}

function num(cfg: AwsConfig, key: string, fallback: number) {
  const value = Number(cfg[key]);
  return Number.isFinite(value) ? value : fallback;
}

export function applyAws(config: NodeConfig, service: string, cfg: AwsConfig): NodeConfig {
  const next = { ...config };
  if (service === "ec2") {
    const spec = EC2[String(cfg.instance_type)] ?? EC2["m7g.medium"];
    next.replicas = Math.max(1, Math.round(num(cfg, "count", 1)));
    next.capacity_rps = RPS_PER_VCPU * spec[0] * spec[2];
    next.latency_ms = Math.max(1, num(cfg, "duration_ms", 20));
  } else if (service === "lambda") {
    const memory = Math.min(10240, Math.max(128, num(cfg, "memory_mb", 1769)));
    const duration = Math.max(1, num(cfg, "duration_ms", 20));
    const timeout = Math.min(1800, Math.max(1, num(cfg, "timeout_s", 3))) * 1000;
    const latency = duration * (LAMBDA_MB / memory);
    next.replicas = Math.max(1, Math.round(num(cfg, "concurrency", 1)));
    next.capacity_rps = latency >= timeout ? 0 : Math.min(LAMBDA_SYNC, 1000 / latency);
    next.latency_ms = latency;
    next.timeout_ms = timeout;
  } else if (service === "fargate") {
    const cpu = num(cfg, "vcpu", 1);
    const choices = FARGATE_GB[String(cpu)] ?? FARGATE_GB["1"];
    const memory = choices.includes(num(cfg, "memory_gb", choices[0])) ? num(cfg, "memory_gb", choices[0]) : choices[0];
    next.replicas = Math.max(1, Math.round(num(cfg, "desired", 1)));
    next.capacity_rps = RPS_PER_VCPU * (FARGATE_GB[String(cpu)] ? cpu : 1);
    next.latency_ms = Math.max(1, num(cfg, "duration_ms", 28));
    void memory;
  } else if (service === "rds") {
    const spec = RDS[String(cfg.instance_class)] ?? RDS["db.m7g.large"];
    next.replicas = 1;
    next.capacity_rps = RPS_PER_VCPU * spec[0] * spec[2];
    next.latency_ms = 8;
    next.write_latency_ms = 8;
    next.write_capacity_factor = 1;
  } else if (service === "elasticache") {
    next.replicas = Math.max(1, Math.round(num(cfg, "nodes", 1)));
    next.hit_rate = Math.min(1, Math.max(0, num(cfg, "hit_rate", 0.92)));
    next.latency_ms = 2;
    next.capacity_rps = 5000;
  } else if (service === "sqs") {
    next.replicas = 1;
    next.capacity_rps = cfg.queue_type === "fifo" ? 3000 : 100000;
    next.max_queue = 120000;
    next.latency_ms = 2;
  } else if (service === "dynamodb") {
    const rcu = Math.max(1, num(cfg, "rcu", 1));
    const wcu = Math.max(1, num(cfg, "wcu", 1));
    const read = cfg.consistency === "eventual" ? rcu * 2 : rcu;
    next.replicas = 1;
    next.capacity_rps = read;
    next.write_capacity_factor = wcu / read;
    next.latency_ms = 8;
    next.write_latency_ms = 8;
    next.max_queue = 1;
  } else if (service === "cloudfront") {
    next.replicas = 1;
    next.hit_rate = Math.min(1, Math.max(0, num(cfg, "hit_rate", 0.55)));
    next.latency_ms = 18;
    next.capacity_rps = 8000;
  } else if (service === "alb") {
    next.replicas = 1;
    next.latency_ms = 2;
    next.capacity_rps = 10000;
    next.prefix_bias = 0;
  } else if (service === "apigateway") {
    next.replicas = 1;
    next.rate_limit_rps = Math.max(1, num(cfg, "rate_rps", 10000));
    next.latency_ms = 4;
    next.capacity_rps = 4000;
  } else if (service === "bedrock") {
    next.replicas = 1;
    next.capacity_rps = 20;
    next.latency_ms = 0;
    next.ttft_ms = Math.max(0, num(cfg, "ttft_ms", 40));
    next.token_ms = Math.max(0, num(cfg, "token_ms", 2));
    next.context_tokens = Math.max(0, num(cfg, "max_tokens", 64));
  } else if (service === "bedrock-kb") {
    next.replicas = 1;
    next.capacity_rps = 2000;
    next.latency_ms = 8;
    next.hit_rate = Math.min(1, Math.max(0, num(cfg, "hit_rate", 0.2)));
  } else if (service === "bedrock-agent") {
    const cap = Math.max(1, Math.round(num(cfg, "max_turns", 4)));
    next.replicas = 1;
    next.capacity_rps = 80;
    next.latency_ms = 6;
    next.max_turns = cap;
    next.turns = Math.min(Math.max(1, Math.round(num(cfg, "turns", 4))), cap);
  }
  return next;
}

export function makeServiceNode(piece: AwsPiece, label: string, index: number, nodes: ArchNode[], defaults: NodeConfig): ArchNode {
  const count = nodes.filter((node) => node.data.service === piece.id && piece.id).length;
  const right = nodes.reduce((max, node) => Math.max(max, node.position.x), -220);
  const serviceConfig = { ...piece.defaults };
  return {
    id: `${piece.kind}-${Math.random().toString(36).slice(2, 7)}`,
    type: "arch",
    position: { x: right + 260, y: 150 + (index % 3) * 36 },
    initialWidth: 196,
    initialHeight: 96,
    data: {
      kind: piece.kind,
      name: count ? `${label} ${count + 1}` : label,
      config: piece.id ? applyAws(fillConfig(defaults), piece.id, serviceConfig) : fillConfig(defaults),
      fault: { ...EMPTY_FAULT },
      service: piece.id,
      serviceConfig,
    },
  };
}
