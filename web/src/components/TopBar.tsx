import { pct, rps, seconds } from "../format";
import { usePrefs } from "../prefs";
import type { Schedule, Snapshot, Workload } from "../types";

type Props = {
  group: string;
  backName: string;
  onHome: () => void;
  name: string;
  workload: Workload;
  playing: boolean;
  speed: number;
  time: number;
  snap: Snapshot | null;
  error: string | null;
  onName: (name: string) => void;
  onWorkload: (workload: Workload) => void;
  onPlay: () => void;
  onReset: () => void;
  onSpeed: (speed: number) => void;
  onBreak: () => void;
  schedules: Schedule[];
  onSave: () => void;
  onExport: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onIac: () => void;
  onImport: (file: File) => void;
};

export function TopBar(props: Props) {
  const { locale, setLocale, theme, setTheme, t } = usePrefs();
  const global = props.snap?.global;
  return (
    <header className="topbar">
      <div className="brand">
        <button type="button" className="back" onClick={props.onHome} aria-label={t.backTo(props.backName)}>
          <span className="kicker">Arquilab · {props.group}</span>
          <strong>← {props.backName}</strong>
        </button>
      </div>
      <label className="name">
        <span className="kicker">{t.design}</span>
        <input value={props.name} onChange={(event) => props.onName(event.target.value)} />
      </label>
      <div className="traffic">
        <div className="stepper compact hint">
          <span className="hint-label">req/s</span>
          <span className="hint-bubble" role="tooltip">{t.rpsHint}</span>
          <div>
            <button type="button" onClick={() => props.onWorkload({ ...props.workload, rps: Math.max(0, props.workload.rps - 10) })}>
              −
            </button>
            <input
              type="number"
              min={0}
              value={props.workload.rps}
              onChange={(event) => {
                const rpsValue = Number(event.target.value);
                if (Number.isFinite(rpsValue)) props.onWorkload({ ...props.workload, rps: Math.max(0, rpsValue) });
              }}
            />
            <button type="button" onClick={() => props.onWorkload({ ...props.workload, rps: props.workload.rps + 10 })}>
              +
            </button>
          </div>
        </div>
        <label className="ratio hint">
          <span className="hint-label">{t.reads(Math.round(props.workload.read_ratio * 100))}</span>
          <span className="hint-bubble" role="tooltip">{t.readsHint}</span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={props.workload.read_ratio}
            onChange={(event) => props.onWorkload({ ...props.workload, read_ratio: Number(event.target.value) })}
          />
        </label>
      </div>
      <div className="run">
        <button type="button" className="primary play" onClick={props.onPlay} aria-pressed={props.playing}>
          {props.playing ? t.pause : t.play}
        </button>
        <button type="button" onClick={props.onReset}>
          {t.reset}
        </button>
        <button type="button" onClick={props.onBreak}>
          {t.break}
        </button>
        <div className="speeds" role="group" aria-label={t.speed}>
          {[1, 2, 4].map((value) => (
            <button key={value} type="button" className={props.speed === value ? "on" : ""} onClick={() => props.onSpeed(value)}>
              {value}×
            </button>
          ))}
        </div>
      </div>
      <div className="live-read">
        <span>{props.playing ? seconds(props.time) : props.snap ? t.pausedAt(seconds(props.time)) : t.waiting}</span>
        {global && (
          <span>
            {rps(global.success_rps)} ok · {pct(global.error_rate)} err
            {global.bottleneck ? ` · ${global.bottleneck}` : ""}
          </span>
        )}
        {props.error && <span className="hot">{shortError(props.error)}</span>}
        <ScheduleRead time={props.snap?.schedule?.time_s ?? props.time} schedules={props.schedules} snap={props.snap} />
      </div>
      <div className="file-actions">
        <button type="button" className="primary" onClick={props.onSave}>
          {t.save}
        </button>
        <button type="button" onClick={props.onUndo}>
          {t.undo}
        </button>
        <button type="button" onClick={props.onRedo}>
          {t.redo}
        </button>
        <button type="button" onClick={props.onExport}>
          {t.export}
        </button>
        <button type="button" onClick={props.onIac}>
          {t.iac}
        </button>
        <label className="file">
          {t.import}
          <input
            type="file"
            accept="application/json,.json"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) props.onImport(file);
              event.target.value = "";
            }}
          />
        </label>
      </div>
      <div className="prefs" role="group" aria-label={t.language}>
        <button type="button" className={locale === "es" ? "on" : ""} onClick={() => setLocale("es")} aria-pressed={locale === "es"}>
          ES
        </button>
        <button type="button" className={locale === "en" ? "on" : ""} onClick={() => setLocale("en")} aria-pressed={locale === "en"}>
          EN
        </button>
        <button
          type="button"
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          aria-pressed={theme === "light"}
          aria-label={theme === "dark" ? t.themeToLight : t.themeToDark}
        >
          {theme === "dark" ? t.themeToLight : t.themeToDark}
        </button>
      </div>
    </header>
  );
}

function ScheduleRead({ time, schedules, snap }: { time: number; schedules: Schedule[]; snap: Snapshot | null }) {
  const { t } = usePrefs();
  if (schedules.length === 0) return null;
  const active = schedules.some((item) => item.duration_s > 0 && item.start_s <= time && time < item.start_s + item.duration_s);
  const end = Math.max(...schedules.map((item) => item.start_s + Math.max(0, item.duration_s)));
  const phase = active ? t.phaseBroken : time >= end ? t.phaseBack : t.phaseHealthy;
  const running = (snap?.schedule?.active ?? []).map((item) => `${item.target_name} · ${t.faultKind(item.kind)}`).join(", ");
  const notes = (snap?.schedule?.overlaps ?? []).map((item) => t.overlap(item.target_name, t.faultKind(item.winner), t.faultKind(item.loser)));
  return (
    <span>
      {phase}
      {running ? ` · ${running}` : ""}
      {notes.length > 0 ? ` · ${notes.join(" ")}` : ""}
    </span>
  );
}

function shortError(message: string) {
  try {
    const parsed = JSON.parse(message) as { detail?: unknown };
    if (typeof parsed.detail === "string") return parsed.detail;
  } catch {
    /* texto plano */
  }
  return message.slice(0, 160);
}
