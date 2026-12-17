import { applyAws, AWS_PIECES, pieceFields, type AwsConfig } from "../aws";
import { ms, pct, rps } from "../format";
import { useLive } from "../live";
import { usePrefs } from "../prefs";
import { Lab } from "./Lab";
import type { ArchEdge, ArchNode, DesignPayload, Objective, Schedule, Snapshot } from "../types";

type Props = {
  node?: ArchNode;
  edge?: ArchEdge;
  snap: Snapshot | null;
  onNode: (id: string, patch: (node: ArchNode) => ArchNode) => void;
  onEdge: (id: string, patch: (edge: ArchEdge) => ArchEdge) => void;
  onDeleteNode: (id: string) => void;
  onDeleteEdge: (id: string) => void;
  schedules: Schedule[];
  onSchedules: (schedules: Schedule[]) => void;
  design: DesignPayload;
  objective: Objective | null;
  onObjective: (objective: Objective | null) => void;
  showCost: boolean;
};

export function Inspector(props: Props) {
  const { t } = usePrefs();
  const global = props.snap?.global;
  const read = global ? ms(global.read_p50_ms) : "";
  const detail = global
    ? `${global.write_p50_ms > 0 ? t.readWrite(read, ms(global.write_p50_ms)) : t.readOnly(read)}${global.bottleneck ? ` · ${t.bottleneck(global.bottleneck)}` : ""}`
    : "";
  return (
    <aside className="inspector">
      <section className="readout">
        <p className="kicker">{t.reading}</p>
        {!global && <p className="quiet">{t.idleHint}</p>}
        {global && (
          <>
            <div className="metrics">
              <Metric label={t.typical} value={ms(global.p50_ms)} />
              <Metric label="p95" value={ms(global.p95_ms)} />
              <Metric label={t.error} value={pct(global.error_rate)} hot={global.error_rate >= 0.05} />
              <Metric label="ok" value={`${rps(global.success_rps)} r/s`} />
            </div>
            <p className="quiet">{detail}</p>
            {props.snap?.verdict?.set && (
              <p className={props.snap.verdict.pass ? "quiet" : "hot"}>
                {props.snap.verdict.pass ? t.passed : t.failed}
                {props.snap.verdict.reasons.length ? ` · ${props.snap.verdict.reasons.join(", ")}` : ""}
                {props.snap.verdict.bottleneck ? ` · ${props.snap.verdict.bottleneck}` : ""}
                {props.snap.verdict.phase ? ` · ${props.snap.verdict.phase}` : ""}
              </p>
            )}
          </>
        )}
        <p className="assumption">{t.assumption}</p>
      </section>
      <Lab design={props.design} objective={props.objective} onObjective={props.onObjective} showCost={props.showCost} />
      {props.node && (
        <NodeForm
          node={props.node}
          onNode={props.onNode}
          onDelete={props.onDeleteNode}
          schedules={props.schedules.filter((item) => item.target === "node" && item.target_id === props.node?.id)}
          onSchedules={(next) => props.onSchedules(mergeSchedules(props.schedules, props.node?.id ?? "", "node", next))}
        />
      )}
      {!props.node && props.edge && (
        <EdgeForm
          edge={props.edge}
          onEdge={props.onEdge}
          onDelete={props.onDeleteEdge}
          schedules={props.schedules.filter((item) => item.target === "edge" && item.target_id === props.edge?.id)}
          onSchedules={(next) => props.onSchedules(mergeSchedules(props.schedules, props.edge?.id ?? "", "edge", next))}
        />
      )}
      {!props.node && !props.edge && (
        <section>
          <p className="kicker">{t.howToRead}</p>
          <ul className="legend">
            <li><i data-status="ok" /> {t.lampOk}</li>
            <li><i data-status="busy" /> {t.lampBusy}</li>
            <li><i data-status="hot" /> {t.lampHot}</li>
          </ul>
          <p className="quiet">{t.selectHint}</p>
        </section>
      )}
    </aside>
  );
}

function Metric({ label, value, hot }: { label: string; value: string; hot?: boolean }) {
  return (
    <div className={hot ? "metric hot" : "metric"}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function NodeForm({
  node,
  onNode,
  onDelete,
  schedules,
  onSchedules,
}: {
  node: ArchNode;
  onNode: Props["onNode"];
  onDelete: (id: string) => void;
  schedules: Schedule[];
  onSchedules: (schedules: Schedule[]) => void;
}) {
  const { t } = usePrefs();
  const config = node.data.config;
  const fault = node.data.fault;
  const setConfig = (patch: Partial<typeof config>) =>
    onNode(node.id, (current) => ({
      ...current,
      data: { ...current.data, config: { ...current.data.config, ...patch } },
    }));
  const setFault = (patch: Partial<typeof fault>) =>
    onNode(node.id, (current) => ({
      ...current,
      data: { ...current.data, fault: { ...current.data.fault, ...patch } },
    }));

  return (
    <section>
      <details className="about">
        <summary>{t.whatItDoes}</summary>
        <p>{node.data.service ? t.awsBlurbs[node.data.service] : t.about[node.data.kind]}</p>
      </details>
      <p className="kicker">{t.box}</p>
      <label>
        <Tip label={t.name} hint={t.hints.name} />
        <input value={node.data.name} onChange={(event) => onNode(node.id, (current) => ({ ...current, data: { ...current.data, name: event.target.value } }))} />
      </label>
      {node.data.service && (
        <ServiceFields
          service={node.data.service}
          values={node.data.serviceConfig ?? {}}
          onChange={(serviceConfig) =>
            onNode(node.id, (current) => ({
              ...current,
              data: {
                ...current.data,
                serviceConfig,
                config: applyAws(current.data.config, current.data.service ?? "", serviceConfig),
              },
            }))
          }
        />
      )}
      {!node.data.service && node.data.kind !== "traffic" && (
        <>
          <Stepper
            label={t.replicas}
            hint={t.hints.replicas}
            value={config.replicas}
            min={1}
            max={40}
            onChange={(replicas) => setConfig({ replicas })}
          />
          <NumberField label={t.capacity} hint={t.hints.capacity} value={config.capacity_rps} onChange={(capacity_rps) => setConfig({ capacity_rps })} />
          <NumberField label={t.latency} hint={t.hints.latency} value={config.latency_ms} onChange={(latency_ms) => setConfig({ latency_ms })} />
          <NumberField label={t.maxQueue} hint={t.hints.maxQueue} value={config.max_queue} onChange={(max_queue) => setConfig({ max_queue })} />
        </>
      )}
      {!node.data.service && (node.data.kind === "cache" || node.data.kind === "cdn") && (
        <label>
          <Tip label={t.hitRate(Math.round(config.hit_rate * 100))} hint={t.hints.hitRate} />
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={config.hit_rate}
            onChange={(event) => setConfig({ hit_rate: Number(event.target.value) })}
          />
        </label>
      )}
      {!node.data.service && node.data.kind === "index" && (
        <label>
          <Tip label={t.hitRate(Math.round(config.hit_rate * 100))} hint={t.hints.hitRate} />
          <input type="range" min={0} max={1} step={0.01} value={config.hit_rate} onChange={(event) => setConfig({ hit_rate: Number(event.target.value) })} />
        </label>
      )}
      {!node.data.service && node.data.kind === "model" && (
        <>
          <NumberField label={t.ttft} hint={t.hints.ttft} value={config.ttft_ms} onChange={(ttft_ms) => setConfig({ ttft_ms })} />
          <NumberField label={t.token} hint={t.hints.token} value={config.token_ms} onChange={(token_ms) => setConfig({ token_ms })} />
          <NumberField label={t.context} hint={t.hints.context} value={config.context_tokens} onChange={(context_tokens) => setConfig({ context_tokens })} />
        </>
      )}
      {!node.data.service && node.data.kind === "agent" && (
        <>
          <Stepper label={t.turns} hint={t.hints.turns} value={config.turns} min={1} max={8} onChange={(turns) => setConfig({ turns })} />
          <Stepper label={t.maxTurns} hint={t.hints.maxTurns} value={config.max_turns} min={1} max={8} onChange={(max_turns) => setConfig({ max_turns })} />
        </>
      )}
      {node.data.kind === "router" && (
        <label>
          <Tip label={t.easy(Math.round(config.easy_ratio * 100))} hint={t.hints.easy} />
          <input type="range" min={0} max={1} step={0.05} value={config.easy_ratio} onChange={(event) => setConfig({ easy_ratio: Number(event.target.value) })} />
        </label>
      )}
      {node.data.kind === "predictor" && (
        <Stepper label={t.planSteps} hint={t.hints.steps} value={config.plan_steps} min={1} max={12} onChange={(plan_steps) => setConfig({ plan_steps })} />
      )}
      {!node.data.service && node.data.kind === "lb" && (
        <label>
          <Tip label={t.prefix(Math.round(config.prefix_bias * 100))} hint={t.hints.prefix} />
          <input type="range" min={0} max={1} step={0.05} value={config.prefix_bias} onChange={(event) => setConfig({ prefix_bias: Number(event.target.value) })} />
        </label>
      )}
      {!node.data.service && node.data.kind === "gateway" && (
        <NumberField label={t.limit} hint={t.hints.limit} value={config.rate_limit_rps} onChange={(rate_limit_rps) => setConfig({ rate_limit_rps })} />
      )}
      {!node.data.service && node.data.kind === "db" && (
        <>
          <NumberField label={t.writeLatency} hint={t.hints.writeLatency} value={config.write_latency_ms} onChange={(write_latency_ms) => setConfig({ write_latency_ms })} />
          <label>
            <Tip label={t.writeCapacity(Math.round(config.write_capacity_factor * 100))} hint={t.hints.writeCapacity} />
            <input
              type="range"
              min={0.05}
              max={1}
              step={0.05}
              value={config.write_capacity_factor}
              onChange={(event) => setConfig({ write_capacity_factor: Number(event.target.value) })}
            />
          </label>
        </>
      )}
      {node.data.kind !== "traffic" && (
        <>
          <label>
            <Tip label={t.fault} hint={t.hints.fault} />
            <select value={fault.mode} onChange={(event) => setFault({ mode: event.target.value as typeof fault.mode })}>
              <option value="ok">{t.faultOk}</option>
              <option value="down">{t.faultDown}</option>
              <option value="slow">{t.faultSlow}</option>
              <option value="degraded">{t.faultDegraded}</option>
            </select>
          </label>
          {fault.mode === "slow" && (
            <Stepper label={t.slower} hint={t.hints.slower} value={fault.slow_factor} min={2} max={12} onChange={(slow_factor) => setFault({ slow_factor })} />
          )}
          {fault.mode === "degraded" && (
            <Stepper
              label={t.replicasOut}
              hint={t.hints.replicasOut}
              value={fault.replicas_killed}
              min={1}
              max={Math.max(1, config.replicas)}
              onChange={(replicas_killed) => setFault({ replicas_killed })}
            />
          )}
        </>
      )}
      {node.data.kind !== "traffic" && (
        <ScheduleEditor
          items={schedules}
          kinds={["down", "slow", "degraded"]}
          addLabel={t.addFault}
          onChange={onSchedules}
          onAdd={() =>
            onSchedules([
              ...schedules,
              freshSchedule("node", node.id, "slow"),
            ])
          }
        />
      )}
      <button type="button" className="ghost" onClick={() => onDelete(node.id)}>
        {t.removeBox}
      </button>
    </section>
  );
}

function EdgeForm({
  edge,
  onEdge,
  onDelete,
  schedules,
  onSchedules,
}: {
  edge: ArchEdge;
  onEdge: Props["onEdge"];
  onDelete: (id: string) => void;
  schedules: Schedule[];
  onSchedules: (schedules: Schedule[]) => void;
}) {
  const { t } = usePrefs();
  const { snap } = useLive();
  const data = edge.data ?? { reads: true, writes: true, retries: 0, circuit_breaker: false, timeout_ms: 0, retry_budget_rps: 0, retry_backoff: 1 };
  const amplification = snap?.edges[edge.id]?.amplification ?? 1;
  const set = (patch: Partial<typeof data>) =>
    onEdge(edge.id, (current) => ({ ...current, data: { ...data, ...current.data, ...patch } }));
  return (
    <section>
      <p className="kicker">{t.wire}</p>
      {amplification > 1.01 && <p className="quiet">{t.amplification(amplification.toFixed(2))}</p>}
      <label className="check">
        <input type="checkbox" checked={data.reads} onChange={(event) => set({ reads: event.target.checked })} />
        <Tip label={t.readsOn} hint={t.hints.reads} />
      </label>
      <label className="check">
        <input type="checkbox" checked={data.writes} onChange={(event) => set({ writes: event.target.checked })} />
        <Tip label={t.writesOn} hint={t.hints.writes} />
      </label>
      <Stepper label={t.retries} hint={t.hints.retries} value={data.retries} min={0} max={5} onChange={(retries) => set({ retries })} />
      <NumberField label={t.retryBudget} hint={t.hints.retryBudget} value={data.retry_budget_rps ?? 0} onChange={(retry_budget_rps) => set({ retry_budget_rps: Math.max(0, retry_budget_rps) })} />
      <NumberField label={t.retryBackoff} hint={t.hints.retryBackoff} value={data.retry_backoff ?? 1} onChange={(retry_backoff) => set({ retry_backoff: Math.max(1, retry_backoff) })} />
      <NumberField label={t.timeout} hint={t.timeoutHint} value={data.timeout_ms ?? 0} onChange={(timeout_ms) => set({ timeout_ms: Math.max(0, timeout_ms) })} />
      <label className="check">
        <input
          type="checkbox"
          checked={data.circuit_breaker}
          onChange={(event) => set({ circuit_breaker: event.target.checked })}
        />
        <Tip label={t.breaker} hint={t.breakerHint} />
      </label>
      <ScheduleEditor
        items={schedules}
        kinds={["latency"]}
        addLabel={t.addLatency}
        onChange={onSchedules}
        onAdd={() => onSchedules([...schedules, freshSchedule("edge", edge.id, "latency")])}
      />
      <button type="button" className="ghost" onClick={() => onDelete(edge.id)}>
        {t.removeWire}
      </button>
    </section>
  );
}

function mergeSchedules(all: Schedule[], targetId: string, target: Schedule["target"], next: Schedule[]) {
  return [...all.filter((item) => item.target !== target || item.target_id !== targetId), ...next];
}

function freshSchedule(target: Schedule["target"], targetId: string, kind: Schedule["kind"]): Schedule {
  return {
    id: `s-${Math.random().toString(36).slice(2, 8)}`,
    target,
    target_id: targetId,
    kind,
    start_s: 20,
    duration_s: 15,
    slow_factor: 4,
    replicas_killed: 1,
    extra_latency_ms: 200,
  };
}

function ScheduleEditor({
  items,
  kinds,
  addLabel,
  onChange,
  onAdd,
}: {
  items: Schedule[];
  kinds: Schedule["kind"][];
  addLabel: string;
  onChange: (items: Schedule[]) => void;
  onAdd: () => void;
}) {
  const { t } = usePrefs();
  const update = (id: string, patch: Partial<Schedule>) =>
    onChange(items.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  return (
    <div className="schedules">
      <p className="kicker">{t.scheduled}</p>
      {items.map((item) => (
        <div key={item.id} className="schedule">
          {kinds.length > 1 && (
            <label>
              <Tip label={t.fault} hint={t.hints.fault} />
              <select value={item.kind} onChange={(event) => update(item.id, { kind: event.target.value as Schedule["kind"] })}>
                {kinds.map((kind) => (
                  <option key={kind} value={kind}>
                    {t.faultKind(kind)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <NumberField label={t.startsAt} hint={t.hints.startsAt} value={item.start_s} onChange={(start_s) => update(item.id, { start_s: Math.max(0, start_s) })} />
          <NumberField label={t.lasts} hint={t.hints.lasts} value={item.duration_s} onChange={(duration_s) => update(item.id, { duration_s: Math.max(0, duration_s) })} />
          {item.kind === "slow" && (
            <Stepper label={t.slower} hint={t.hints.slower} value={item.slow_factor} min={2} max={12} onChange={(slow_factor) => update(item.id, { slow_factor })} />
          )}
          {item.kind === "degraded" && (
            <Stepper
              label={t.replicasOut}
              hint={t.hints.replicasOut}
              value={item.replicas_killed}
              min={1}
              max={12}
              onChange={(replicas_killed) => update(item.id, { replicas_killed })}
            />
          )}
          {item.kind === "latency" && (
            <NumberField
              label={t.extraLatency}
              hint={t.hints.extraLatency}
              value={item.extra_latency_ms}
              onChange={(extra_latency_ms) => update(item.id, { extra_latency_ms: Math.max(0, extra_latency_ms) })}
            />
          )}
          <button type="button" className="icon" onClick={() => onChange(items.filter((current) => current.id !== item.id))} aria-label={t.deleteNamed(t.faultKind(item.kind))}>
            ×
          </button>
        </div>
      ))}
      <button type="button" className="ghost" onClick={onAdd}>
        {addLabel}
      </button>
    </div>
  );
}

function Tip({ label, hint }: { label: string; hint: string }) {
  return (
    <span className="hint">
      <span className="hint-label">{label}</span>
      <span className="hint-bubble" role="tooltip">{hint}</span>
    </span>
  );
}

function ServiceFields({
  service,
  values,
  onChange,
}: {
  service: string;
  values: AwsConfig;
  onChange: (values: AwsConfig) => void;
}) {
  const { t } = usePrefs();
  const piece = AWS_PIECES.find((item) => item.id === service);
  if (!piece) return null;
  const set = (key: string, value: string | number) => {
    const next = { ...values, [key]: value };
    if (service === "fargate" && key === "vcpu") {
      const choices = (pieceFields(piece, next).find((field) => field.key === "memory_gb") as { options?: { value: string }[] } | undefined)?.options ?? [];
      if (!choices.some((option) => option.value === String(next.memory_gb))) next.memory_gb = Number(choices[0]?.value ?? 2);
    }
    onChange(next);
  };
  return (
    <>
      {pieceFields(piece, values).map((field) => {
        const label = t.awsFields[field.key] ?? field.key;
        const hint = t.awsHints[field.key] ?? "";
        if (field.kind === "select") {
          return (
            <label key={field.key}>
              <Tip label={label} hint={hint} />
              <select value={String(values[field.key] ?? "")} onChange={(event) => set(field.key, field.key === "vcpu" || field.key === "memory_gb" ? Number(event.target.value) : event.target.value)}>
                {field.options.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>
          );
        }
        if (field.kind === "range") {
          const current = Number(values[field.key] ?? 0);
          return (
            <label key={field.key}>
              <Tip label={`${label} ${Math.round(current * 100)}%`} hint={hint} />
              <input type="range" min={field.min} max={field.max} step={field.step} value={current} onChange={(event) => set(field.key, Number(event.target.value))} />
            </label>
          );
        }
        return (
          <NumberField key={field.key} label={label} hint={hint} value={Number(values[field.key] ?? 0)} onChange={(value) => set(field.key, value)} />
        );
      })}
    </>
  );
}

function NumberField({ label, hint, value, onChange }: { label: string; hint: string; value: number; onChange: (value: number) => void }) {
  return (
    <label>
      <Tip label={label} hint={hint} />
      <input
        type="number"
        min={0}
        value={Number.isFinite(value) ? value : 0}
        onChange={(event) => {
          const next = Number(event.target.value);
          if (Number.isFinite(next)) onChange(next);
        }}
      />
    </label>
  );
}

function Stepper({
  label,
  hint,
  value,
  min,
  max,
  onChange,
}: {
  label: string;
  hint: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
}) {
  const { t } = usePrefs();
  return (
    <div className="stepper">
      <Tip label={label} hint={hint} />
      <div>
        <button type="button" onClick={() => onChange(Math.max(min, value - 1))} aria-label={t.less(label)}>
          −
        </button>
        <strong>{value}</strong>
        <button type="button" onClick={() => onChange(Math.min(max, value + 1))} aria-label={t.more(label)}>
          +
        </button>
      </div>
    </div>
  );
}
