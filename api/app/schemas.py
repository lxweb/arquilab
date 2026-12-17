from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

NodeType = Literal[
    "traffic",
    "cdn",
    "lb",
    "gateway",
    "app",
    "cache",
    "db",
    "queue",
    "worker",
    "external",
    "model",
    "index",
    "agent",
    "router",
    "predictor",
]

FaultMode = Literal["ok", "down", "slow", "degraded"]


class NodeConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    replicas: int = 1
    capacity_rps: float = 100
    latency_ms: float = 10
    max_queue: float = 200
    hit_rate: float = 0.9
    rate_limit_rps: float = 1000
    write_latency_ms: float = 12
    write_capacity_factor: float = 0.4
    timeout_ms: float = 800
    ttft_ms: float = 0
    token_ms: float = 0
    context_tokens: float = 0
    plan_steps: int = 1
    turns: int = 1
    max_turns: int = 1
    easy_ratio: float = 1
    prefix_bias: float = 0


class FaultModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: FaultMode = "ok"
    slow_factor: float = 4
    replicas_killed: int = 1


class DesignNode(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    type: NodeType
    name: str
    x: float = 0
    y: float = 0
    config: NodeConfig = Field(default_factory=NodeConfig)
    fault: FaultModel = Field(default_factory=FaultModel)
    service: str = ""
    service_config: dict[str, Any] = Field(default_factory=dict)


class DesignEdge(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    source: str
    target: str
    reads: bool = True
    writes: bool = True
    retries: int = 0
    circuit_breaker: bool = False
    timeout_ms: float = 0
    retry_budget_rps: float = 0
    retry_backoff: float = 1


class Schedule(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    target: Literal["node", "edge"]
    target_id: str
    kind: Literal["down", "slow", "degraded", "latency"]
    start_s: float = 0
    duration_s: float = 10
    slow_factor: float = 4
    replicas_killed: int = 1
    extra_latency_ms: float = 100


class Objective(BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_p95_ms: float | None = None
    max_error: float | None = None


class Workload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    rps: float = 100
    read_ratio: float = 0.9


class NodePatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    config: dict[str, Any] = Field(default_factory=dict)
    fault: dict[str, Any] = Field(default_factory=dict)


class EdgePatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reads: bool | None = None
    writes: bool | None = None
    retries: int | None = None
    circuit_breaker: bool | None = None
    timeout_ms: float | None = None
    retry_budget_rps: float | None = None
    retry_backoff: float | None = None


class Fix(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: str
    workload: dict[str, Any] = Field(default_factory=dict)
    nodes: dict[str, NodePatch] = Field(default_factory=dict)
    edges: dict[str, EdgePatch] = Field(default_factory=dict)


class Design(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    slug: str | None = None
    name: str = ""
    nodes: list[DesignNode]
    edges: list[DesignEdge]
    workload: Workload = Field(default_factory=Workload)
    story: str = ""
    fix: Fix | None = None
    schedules: list[Schedule] = Field(default_factory=list)
    objective: Objective | None = None
    family: str = ""
    updated_at: str | None = None


class SweepRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    design: Design
    knob: Literal["hit_rate", "replicas", "latency", "capacity", "timeout", "rps"]
    start: float
    end: float
    step: float
    target_id: str = ""


class StepRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    design: Design
    state: dict[str, Any] = Field(default_factory=dict)
    dt: float = 0.2


class KindInfo(BaseModel):
    type: NodeType
    label: str
    blurb: str
    defaults: NodeConfig


class OpenRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    kind: Literal["study", "project", "base"]
    ref: str


class RunReport(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bottleneck: str | None = None
    error_rate: float = 0
    p95_ms: float = 0
