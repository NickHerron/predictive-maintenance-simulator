export type Severity = "watch" | "inspect" | "stop" | null;

export interface DeskAsset {
  tag: string;
  name: string;
  asset_class: string;
  location: string;
  criticality: string;
  runtime_hours: number;
  hours_since_service: number;
  service_interval_hours: number;
  last_service_at: string | null;
  active_fault: string | null;
  health: number;
  severity: Severity;
  failure_probability: number;
  open_alerts: number;
  latest: {
    temperature_c: number;
    vibration_mm_s: number;
    pressure_bar: number;
    load_pct: number;
  };
}

export interface AlertRow {
  id: number;
  tag: string;
  asset_name: string;
  rule_id: string;
  signal: string;
  severity: Exclude<Severity, null>;
  status: string;
  explanation: string;
  value: number;
  threshold: number;
  opened_at: string;
  updated_at: string;
}

export interface WorkOrder {
  id: number;
  tag: string;
  asset_name: string;
  title: string;
  work_type: string;
  status: string;
  priority: string;
  scheduled_for: string;
  notes: string;
}

export interface HistoryRow {
  id: number;
  tag: string;
  work_type: string;
  findings: string;
  completed_at: string;
  hours_at_service: number;
  cleared_fault: string | null;
}

export interface Reading {
  ts: string;
  temperature_c: number;
  vibration_mm_s: number;
  pressure_bar: number;
  load_pct: number;
  fault_mode: string;
}

export interface Condition {
  tag: string;
  as_of: string;
  severity: Severity;
  hits: Array<{
    rule_id: string;
    signal: string;
    severity: string;
    value: number;
    threshold: number;
    explanation: string;
  }>;
  features: Record<string, { latest: number; robust_z: number; ewma_z: number; classic_z: number }>;
  health: { health: number; formula: string; components: Record<string, number | string | null> };
  failure_probability: {
    probability: number;
    horizon: string;
    formula: string;
    assumptions: string[];
    limits: string[];
    not_a_real_world_prediction: boolean;
  };
  operating_context: {
    runtime_hours: number;
    hours_since_service: number;
    load_pct: number;
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail || "Request failed");
  }
  return response.json() as Promise<T>;
}

export const api = {
  meta: () => request<{ disclaimer: string; plant_timezone: string }>("/api/meta"),
  desk: () => request<{ assets: DeskAsset[]; open_alerts: number; scheduled_work: number }>("/api/desk"),
  condition: (tag: string) => request<Condition>(`/api/assets/${tag}/condition`),
  readings: (tag: string) => request<Reading[]>(`/api/assets/${tag}/readings?limit=240`),
  alerts: () => request<AlertRow[]>("/api/alerts"),
  acknowledge: (id: number) => request<AlertRow>(`/api/alerts/${id}/acknowledge`, { method: "POST" }),
  workOrders: () => request<WorkOrder[]>("/api/work-orders"),
  history: () => request<HistoryRow[]>("/api/maintenance/history"),
  createOrder: (payload: Record<string, string>) =>
    request<WorkOrder>("/api/work-orders", { method: "POST", body: JSON.stringify(payload) }),
  startOrder: (id: number) => request<WorkOrder>(`/api/work-orders/${id}/start`, { method: "POST" }),
  completeOrder: (id: number, findings: string) =>
    request(`/api/work-orders/${id}/complete`, {
      method: "POST",
      body: JSON.stringify({ findings, clear_alerts: true, clear_fault: true }),
    }),
  inject: (tag: string, mode: string, severity: number) =>
    request(`/api/assets/${tag}/faults`, {
      method: "POST",
      body: JSON.stringify({ mode, severity }),
    }),
  clearFault: (tag: string) => request(`/api/assets/${tag}/faults`, { method: "DELETE" }),
  advance: (minutes: number) =>
    request("/api/sim/advance", { method: "POST", body: JSON.stringify({ minutes }) }),
  reset: () => request("/api/sim/reset", { method: "POST" }),
  sim: () => request<{ seed: number; current_minute: number; fault_modes: string[] }>("/api/sim/state"),
};
