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
