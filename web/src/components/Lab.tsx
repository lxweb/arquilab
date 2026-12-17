import { useState } from "react";
import { compareDesigns, estimateCost, rampDesign, sweepDesign, type CostCloud, type TrialPoint } from "../api";
import { pct, rps } from "../format";
import { usePrefs } from "../prefs";
import type { DesignPayload, Objective } from "../types";

type Props = {
  design: DesignPayload;
  objective: Objective | null;
  onObjective: (objective: Objective | null) => void;
  showCost: boolean;
};

export function Lab({ design, objective, onObjective, showCost }: Props) {
  const { t } = usePrefs();
  const [report, setReport] = useState("");
  const [points, setPoints] = useState<TrialPoint[]>([]);
  const [knob, setKnob] = useState("hit_rate");
  const [target, setTarget] = useState("");
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(0.95);
  const [step, setStep] = useState(0.2);
  const [base, setBase] = useState<DesignPayload | null>(null);
  const [busy, setBusy] = useState(false);
  const [cost, setCost] = useState<CostCloud[] | null>(null);
  const [costError, setCostError] = useState("");

  async function run(task: () => Promise<void>) {
    setBusy(true);
    try {
      await task();
    } catch (err) {
      setReport(err instanceof Error ? err.message : "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <p className="kicker">{t.lab}</p>
      <div className="lab-actions">
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              const result = await rampDesign(design);
              const broken = result.break;
              setPoints(result.steps);
              setReport(
                broken
                  ? `${t.breaksAt(broken.bottleneck ?? "—", rps(broken.rps))} · p95 ${Math.round(broken.p95_ms)} ms · ${pct(broken.error_rate)}${result.last_healthy ? ` · ${t.lastHealthy(rps(result.last_healthy.rps))}` : ""}`
                  : t.noBreak,
              );
            })
          }
        >
          {t.runRamp}
        </button>
        <button type="button" disabled={busy} onClick={() => setBase(structuredClone(design))}>
          {t.saveBase}
        </button>
        <button type="button" disabled={!base || busy} onClick={() => setBase(null)}>
          {t.clearBase}
        </button>
        <button
          type="button"
          disabled={!base || busy}
          onClick={() =>
            void run(async () => {
              if (!base) return;
              const diff = await compareDesigns(base, design);
              setPoints([]);
              setReport(`${t.changed}: ${diff.inputs.join(", ") || "—"} · p95 ${Math.round(diff.before.p95_ms)}→${Math.round(diff.after.p95_ms)} · err ${pct(diff.before.error_rate)}→${pct(diff.after.error_rate)}`);
            })
          }
        >
          {t.compare}
        </button>
      </div>
      <label>
        {t.knob}
        <select value={knob} onChange={(event) => setKnob(event.target.value)}>
          <option value="hit_rate">hit</option>
          <option value="replicas">{t.replicas}</option>
          <option value="latency">{t.latency}</option>
          <option value="capacity">{t.capacity}</option>
          <option value="timeout">{t.timeout}</option>
          <option value="rps">req/s</option>
        </select>
      </label>
      <label>
        {t.box}
        <select value={target} onChange={(event) => setTarget(event.target.value)}>
          <option value="">—</option>
          {knob !== "timeout" &&
            design.nodes.map((node) => (
              <option key={node.id} value={node.id}>
                {node.name}
              </option>
            ))}
          {knob === "timeout" &&
            design.edges.map((edge) => (
              <option key={edge.id} value={edge.id}>
                {edge.source} → {edge.target}
              </option>
            ))}
        </select>
      </label>
      <div className="lab-range">
        <label>
          {t.from}
          <input type="number" value={start} onChange={(event) => setStart(Number(event.target.value))} />
        </label>
        <label>
          {t.to}
          <input type="number" value={end} onChange={(event) => setEnd(Number(event.target.value))} />
        </label>
        <label>
          {t.step}
          <input type="number" value={step} onChange={(event) => setStep(Number(event.target.value))} />
        </label>
      </div>
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          void run(async () => {
            const result = await sweepDesign(design, knob, start, end, step || 0.1, target);
            setPoints(result.points);
            const stop = result.first_unhealthy;
            setReport(stop ? t.breaksAt(stop.bottleneck ?? "—", String(stop.value)) : t.noBreak);
          })
        }
      >
        {t.runSweep}
      </button>
      {report && <p className="quiet">{report}</p>}
      {points.length > 0 && (
        <ul className="lab-points">
          {points.map((point) => (
            <li key={`${point.value ?? point.rps}`}>
              {point.value ?? point.rps}: p95 {Math.round(point.p95_ms)} · {pct(point.error_rate)}
              {point.healthy ? "" : ` · ${point.bottleneck ?? t.error}`}
            </li>
          ))}
        </ul>
      )}
      <p className="kicker">{t.objective}</p>
      <label>
        {t.maxP95}
        <input
          type="number"
          value={objective?.max_p95_ms ?? ""}
          onChange={(event) =>
            onObjective({
              max_p95_ms: event.target.value === "" ? null : Number(event.target.value),
              max_error: objective?.max_error ?? null,
            })
          }
        />
      </label>
      <label>
        {t.maxError}
        <input
          type="number"
          step={0.01}
          value={objective?.max_error ?? ""}
          onChange={(event) =>
            onObjective({
              max_p95_ms: objective?.max_p95_ms ?? null,
              max_error: event.target.value === "" ? null : Number(event.target.value),
            })
          }
        />
      </label>
      <p className="kicker">{t.cost}</p>
      {!showCost && <p className="quiet">{t.costStudy}</p>}
      {showCost && (
        <>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                setCostError("");
                try {
                  const result = await estimateCost(design);
                  setCost(result.clouds);
                } catch (err) {
                  setCost(null);
                  setCostError(err instanceof Error ? err.message : "error");
                }
              })
            }
          >
            {t.costRun}
          </button>
          {costError && <p className="hot">{costError}</p>}
          {cost && (
            <>
              <p className="quiet">{t.costNote}</p>
              <ul className="lab-points">
                {cost.map((cloud) => (
                  <li key={cloud.id}>
                    <strong>{cloud.id === "google" ? "Google Cloud" : cloud.id === "azure" ? "Azure" : "AWS"} · {cloud.region}</strong> {t.perMonth(`$${cloud.total_usd.toFixed(2)}`)}
                    <ul>
                      {cloud.lines.map((line) => (
                        <li key={`${cloud.id}-${line.name}-${line.sku}`}>
                          {line.name}: ${line.usd.toFixed(2)} · {line.sku}
                        </li>
                      ))}
                    </ul>
                    {cloud.omitted.length > 0 && <span>{t.costOmit(cloud.omitted)}</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}
