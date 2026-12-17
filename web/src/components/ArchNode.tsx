import { Handle, Position, useUpdateNodeInternals, type NodeProps } from "@xyflow/react";
import { useEffect } from "react";
import { ms, pct, rps } from "../format";
import { useLive } from "../live";
import { usePrefs } from "../prefs";
import type { ArchNode } from "../types";

export function ArchNodeView({ data, id }: NodeProps<ArchNode>) {
  const { t } = usePrefs();
  const { snap } = useLive();
  const live = snap?.nodes[id];
  const updateInternals = useUpdateNodeInternals();
  useEffect(() => {
    updateInternals(id);
  }, [id, updateInternals, data.fault.mode, data.name, data.config.replicas]);
  const util = live?.utilization ?? 0;
  const shownRate = !live
    ? data.kind === "traffic"
      ? null
      : data.config.capacity_rps
    : data.kind === "traffic" || data.kind === "queue"
      ? live.arrival_rps
      : live.throughput_rps;
  const fault =
    data.fault.mode === "down"
      ? t.down
      : data.fault.mode === "slow"
        ? `×${data.fault.slow_factor}`
        : data.fault.mode === "degraded"
          ? `−${data.fault.replicas_killed}`
          : null;

  return (
    <article className="arch-node" data-status={live?.status ?? "idle"}>
      <Handle type="target" position={Position.Left} className="handle" />
      <header>
        <i className="lamp" />
        <div>
          <p className="kind">{t.kinds[data.kind]}</p>
          <h3>{data.name}</h3>
        </div>
        {data.kind !== "traffic" && <span className="reps">{data.config.replicas}×</span>}
      </header>
      {fault && <b className="chip">{fault}</b>}
      <div className="load" aria-hidden>
        <span style={{ width: `${Math.max(0, Math.min(100, util * 100))}%` }} />
      </div>
      <footer>
        <span>{shownRate == null ? "—" : rps(shownRate)}</span>
        <span className="dim">{live ? ms(live.p50_ms) : data.kind === "traffic" ? "origen" : "cap"}</span>
        {live && util >= 1 && <span className="hot">×{util.toFixed(1)}</span>}
        {live && live.error_rate >= 0.01 && <span className="hot">{pct(live.error_rate)}</span>}
        {live && data.kind === "queue" && live.queue >= 1 && <span className="dim">{Math.round(live.queue)} cola</span>}
        {live && data.kind === "index" && live.fresh != null && <span className="dim">{t.fresh(Math.round(live.fresh * 100))}</span>}
      </footer>
      <Handle type="source" position={Position.Right} className="handle" />
    </article>
  );
}
