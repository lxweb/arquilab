export function rps(value: number): string {
  if (!Number.isFinite(value)) return "—";
  if (value >= 100) return Math.round(value).toString();
  return value.toFixed(value >= 10 ? 0 : 1);
}

export function ms(value: number): string {
  if (!Number.isFinite(value)) return "—";
  if (value >= 1000) return `${(value / 1000).toFixed(1)} s`;
  return `${Math.round(value)} ms`;
}

export function pct(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const points = value < 0.1 && value > 0 ? 1 : 0;
  return `${(value * 100).toFixed(points)}%`;
}

export function seconds(value: number): string {
  return `${value.toFixed(1)} s`;
}

export function caseTitle(name: string): string {
  return name.replace(/^(Incidente|Incident):\s*/i, "");
}

export function formatWhen(iso: string, locale: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(date);
}
