import type { DesignPayload, HomePayload, KindInfo, ProjectRun, SimState, Snapshot } from "./types";
import type { Locale } from "./i18n";

let apiLocale: Locale = "es";

export function setApiLocale(locale: Locale) {
  apiLocale = locale;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "Accept-Language": apiLocale,
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    throw new Error((await response.text()) || response.statusText);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function getCatalog() {
  return request<KindInfo[]>("/api/catalog");
}

export function getTemplates() {
  return request<DesignPayload[]>("/api/templates");
}

export function getIncidents() {
  return request<DesignPayload[]>("/api/incidents");
}

export function getDesigns() {
  return request<DesignPayload[]>("/api/designs");
}

export function getDesign(id: string) {
  return request<DesignPayload>(`/api/designs/${id}`);
}

export function getHome() {
  return request<HomePayload>("/api/home");
}

export function remember(kind: "study" | "project" | "base", ref: string) {
  return request<HomePayload>("/api/open", {
    method: "POST",
    body: JSON.stringify({ kind, ref }),
  });
}

export function resolveStudy(slug: string) {
  return request<HomePayload>(`/api/study/${slug}/resolve`, { method: "POST" });
}

export function putRun(id: string, report: Pick<ProjectRun, "bottleneck" | "error_rate" | "p95_ms">) {
  return request<ProjectRun>(`/api/designs/${id}/run`, {
    method: "PUT",
    body: JSON.stringify(report),
  });
}

export function createDesign(design: DesignPayload) {
  return request<DesignPayload>("/api/designs", {
    method: "POST",
    body: JSON.stringify(design),
  });
}

export function updateDesign(id: string, design: DesignPayload) {
  return request<DesignPayload>(`/api/designs/${id}`, {
    method: "PUT",
    body: JSON.stringify(design),
  });
}

export function removeDesign(id: string) {
  return request<void>(`/api/designs/${id}`, { method: "DELETE" });
}

export function simulateStep(design: DesignPayload, state: SimState, dt: number) {
  return request<Snapshot>("/api/simulate/step", {
    method: "POST",
    body: JSON.stringify({ design, state, dt }),
  });
}

export type TrialPoint = {
  rps: number;
  value?: number;
  p50_ms: number;
  p95_ms: number;
  error_rate: number;
  bottleneck: string | null;
  healthy: boolean;
};

export function rampDesign(design: DesignPayload) {
  return request<{ steps: TrialPoint[]; break: TrialPoint | null; last_healthy: TrialPoint | null }>("/api/simulate/ramp", {
    method: "POST",
    body: JSON.stringify(design),
  });
}

export function sweepDesign(design: DesignPayload, knob: string, start: number, end: number, step: number, targetId: string) {
  return request<{ points: TrialPoint[]; first_unhealthy: TrialPoint | null }>("/api/simulate/sweep", {
    method: "POST",
    body: JSON.stringify({ design, knob, start, end, step, target_id: targetId }),
  });
}

export function compareDesigns(before: DesignPayload, after: DesignPayload) {
  return request<{ inputs: string[]; results: string[]; before: TrialPoint; after: TrialPoint }>("/api/simulate/compare", {
    method: "POST",
    body: JSON.stringify({ before, after }),
  });
}

export type CostLine = { name: string; sku: string; usd: number };
export type CostCloud = { id: string; region: string; total_usd: number; lines: CostLine[]; omitted: string[] };

export function estimateCost(design: DesignPayload) {
  return request<{ read_on: string; hours_per_month: number; clouds: CostCloud[] }>("/api/cost", {
    method: "POST",
    body: JSON.stringify(design),
  });
}

export async function downloadIac(design: DesignPayload) {
  const response = await fetch("/api/export/iac", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Accept-Language": apiLocale },
    body: JSON.stringify(design),
  });
  if (!response.ok) throw new Error(await response.text());
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "arquilab-iac.zip";
  link.click();
  URL.revokeObjectURL(url);
}
