import { ms, pct, rps } from "../format";
import { usePrefs } from "../prefs";
import type { ArchEdge, ArchNode, Schedule, Snapshot } from "../types";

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
          </>
        )}
        <p className="assumption">{t.assumption}</p>
      </section>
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
      <p className="kicker">{t.box}</p>
      <label>
        {t.name}
        <input value={node.data.name} onChange={(event) => onNode(node.id, (current) => ({ ...current, data: { ...current.data, name: event.target.value } }))} />
      </label>
      {node.data.kind !== "traffic" && (
        <>
          <Stepper
            label={t.replicas}
            value={config.replicas}
            min={1}
            max={40}
            onChange={(replicas) => setConfig({ replicas })}
          />
          <NumberField label={t.capacity} value={config.capacity_rps} onChange={(capacity_rps) => setConfig({ capacity_rps })} />
          <NumberField label={t.latency} value={config.latency_ms} onChange={(latency_ms) => setConfig({ latency_ms })} />
          <NumberField label={t.maxQueue} value={config.max_queue} onChange={(max_queue) => setConfig({ max_queue })} />
        </>
      )}
      {(node.data.kind === "cache" || node.data.kind === "cdn") && (
        <label>
          {t.hitRate(Math.round(config.hit_rate * 100))}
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
      {node.data.kind === "gateway" && (
        <NumberField label={t.limit} value={config.rate_limit_rps} onChange={(rate_limit_rps) => setConfig({ rate_limit_rps })} />
      )}
      {node.data.kind === "db" && (
        <>
          <NumberField label={t.writeLatency} value={config.write_latency_ms} onChange={(write_latency_ms) => setConfig({ write_latency_ms })} />
          <label>
            {t.writeCapacity(Math.round(config.write_capacity_factor * 100))}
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
            {t.fault}
            <select value={fault.mode} onChange={(event) => setFault({ mode: event.target.value as typeof fault.mode })}>
              <option value="ok">{t.faultOk}</option>
              <option value="down">{t.faultDown}</option>
              <option value="slow">{t.faultSlow}</option>
              <option value="degraded">{t.faultDegraded}</option>
            </select>
          </label>
          {fault.mode === "slow" && (
            <Stepper label={t.slower} value={fault.slow_factor} min={2} max={12} onChange={(slow_factor) => setFault({ slow_factor })} />
          )}
          {fault.mode === "degraded" && (
            <Stepper
              label={t.replicasOut}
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
  const data = edge.data ?? { reads: true, writes: true, retries: 0, circuit_breaker: false, timeout_ms: 0 };
  const set = (patch: Partial<typeof data>) =>
    onEdge(edge.id, (current) => ({ ...current, data: { ...data, ...current.data, ...patch } }));
  return (
    <section>
      <p className="kicker">{t.wire}</p>
      <label className="check">
        <input type="checkbox" checked={data.reads} onChange={(event) => set({ reads: event.target.checked })} />
        {t.readsOn}
      </label>
      <label className="check">
        <input type="checkbox" checked={data.writes} onChange={(event) => set({ writes: event.target.checked })} />
        {t.writesOn}
      </label>
      <Stepper label={t.retries} value={data.retries} min={0} max={5} onChange={(retries) => set({ retries })} />
      <NumberField label={t.timeout} value={data.timeout_ms ?? 0} onChange={(timeout_ms) => set({ timeout_ms: Math.max(0, timeout_ms) })} />
      <p className="quiet">{t.timeoutHint}</p>
      <label className="check">
        <input
          type="checkbox"
          checked={data.circuit_breaker}
          onChange={(event) => set({ circuit_breaker: event.target.checked })}
        />
        {t.breaker}
      </label>
      <p className="quiet">{t.breakerHint}</p>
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
              {t.fault}
              <select value={item.kind} onChange={(event) => update(item.id, { kind: event.target.value as Schedule["kind"] })}>
                {kinds.map((kind) => (
                  <option key={kind} value={kind}>
                    {t.faultKind(kind)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <NumberField label={t.startsAt} value={item.start_s} onChange={(start_s) => update(item.id, { start_s: Math.max(0, start_s) })} />
          <NumberField label={t.lasts} value={item.duration_s} onChange={(duration_s) => update(item.id, { duration_s: Math.max(0, duration_s) })} />
          {item.kind === "slow" && (
            <Stepper label={t.slower} value={item.slow_factor} min={2} max={12} onChange={(slow_factor) => update(item.id, { slow_factor })} />
          )}
          {item.kind === "degraded" && (
            <Stepper
              label={t.replicasOut}
              value={item.replicas_killed}
              min={1}
              max={12}
              onChange={(replicas_killed) => update(item.id, { replicas_killed })}
            />
          )}
          {item.kind === "latency" && (
            <NumberField
              label={t.extraLatency}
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

function NumberField({ label, value, onChange }: { label: string; value: number; onChange: (value: number) => void }) {
  return (
    <label>
      {label}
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
  value,
  min,
  max,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
}) {
  const { t } = usePrefs();
  return (
    <div className="stepper">
      <span>{label}</span>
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
