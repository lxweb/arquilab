import { pct, rps, seconds } from "../format";
import { usePrefs } from "../prefs";
import type { Snapshot, Workload } from "../types";

type Props = {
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
  onSave: () => void;
  onExport: () => void;
  onImport: (file: File) => void;
};

export function TopBar(props: Props) {
  const { locale, setLocale, theme, setTheme, t } = usePrefs();
  const global = props.snap?.global;
  return (
    <header className="topbar">
      <div className="brand">
        <p className="kicker">{t.kicker}</p>
        <h1>Arquilab</h1>
      </div>
      <label className="name">
        <span className="kicker">{t.design}</span>
        <input value={props.name} onChange={(event) => props.onName(event.target.value)} />
      </label>
      <div className="traffic">
        <div className="stepper compact">
          <span>req/s</span>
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
        <label className="ratio">
          {t.reads(Math.round(props.workload.read_ratio * 100))}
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
      </div>
      <div className="file-actions">
        <button type="button" className="primary" onClick={props.onSave}>
          {t.save}
        </button>
        <button type="button" onClick={props.onExport}>
          {t.export}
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

function shortError(message: string) {
  try {
    const parsed = JSON.parse(message) as { detail?: unknown };
    if (typeof parsed.detail === "string") return parsed.detail;
  } catch {
    /* texto plano */
  }
  return message.slice(0, 160);
}
