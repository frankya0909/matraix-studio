// API 客户端 + 类型定义

export interface ConfigOptions {
  provider: string;
  configured_provider: string;
  llm_ready: boolean;
  model: string;
  base_url: string | null;
  langsmith_enabled: boolean;
  langsmith_project: string;
  persona_pools: { id: string; name: string; count: number; editable: boolean }[];
  max_concurrent_trials: number;
}

export interface TaskSummary {
  task_id: string;
  name: string;
  env: "survey" | "chat";
  description: string;
  defaults: {
    sample_size: number;
    mode: string;
    fields: string[];
    filters: Record<string, string[]>;
  };
}

export interface TaskDetail extends TaskSummary {
  instruction: string;
  questionnaire?: {
    id: string;
    title: string;
    description: string;
    questions: {
      id: string;
      prompt: string;
      type: string;
      construct?: string;
      required: boolean;
      options: { id: string; label: string }[];
    }[];
  };
  chatbot?: Record<string, string>;
  scenario?: string;
  max_turns?: number;
}

export interface PersonaItem {
  persona_id: string;
  display_name: string;
  source: string;
  dimension_count: number;
  summary: string;
}

export interface PersonaDetail extends PersonaItem {
  version: string;
  dimensions: Record<string, string>;
  narrative_sections: string[];
}

export interface TrialResult {
  trial_id: string;
  persona_id: string;
  display_name: string;
  status: string;
  env: string;
  artifact: any;
  trajectory: { role: string; content: string; tool_calls?: { name: string; args: any }[] }[];
  checks: any;
  rewards: Record<string, number>;
  error: string | null;
}

export interface RunSummary {
  run_id: string;
  name: string;
  task_id: string;
  env: string;
  status: string;
  created_at: string;
  finished_at: string | null;
  langsmith_url: string | null;
  report?: RunReport;
}

export interface RunReport {
  run_id: string;
  name: string;
  task_id: string;
  env: string;
  created_at: string;
  provider: string;
  model: string;
  n_personas: number;
  n_done: number;
  n_error: number;
  rewards: Record<string, { mean: number; min: number; max: number }>;
  distributions?: Record<
    string,
    | { type: "choice"; prompt: string; options: string[]; labels: Record<string, string>; counts: Record<string, number>; n_answered: number; n: number }
    | { type: "free_text"; prompt: string; answers: string[] }
  >;
  chat?: { summaries: { persona_id: string; display_name: string; summary: string }[] };
  subgroups?: { field: string; groups: { value: string; n: number; mean_overall: number }[] }[];
}

export interface RunEvent {
  seq: number;
  type: string;
  payload: any;
  ts: string;
}

async function get<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const api = {
  config: () => get<ConfigOptions>("/api/config/options"),
  tasks: () => get<{ items: TaskSummary[] }>("/api/tasks"),
  task: (id: string) => get<TaskDetail>(`/api/tasks/${id}`),
  personas: (params: { q?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    qs.set("limit", String(params.limit ?? 60));
    qs.set("offset", String(params.offset ?? 0));
    return get<{ total: number; items: PersonaItem[] }>(`/api/personas?${qs}`);
  },
  persona: (id: string) => get<PersonaDetail>(`/api/personas/${id}`),
  personaNarrative: async (id: string) => {
    const res = await fetch(`/api/personas/${id}/narrative`, { method: "POST" });
    return res.json() as Promise<{ persona_id: string; system_prompt: string }>;
  },
  createRun: async (body: {
    task_id: string;
    name?: string;
    sampling: { n: number; seed: number; mode: string; fields: string[]; filters: Record<string, string[]>; use_1m: boolean };
    provider?: string | null;
    model_name?: string | null;
  }) => {
    const res = await fetch("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`${res.status}`);
    return res.json() as Promise<{ run_id: string; name: string; task_id: string; status: string }>;
  },
  runs: () => get<{ items: RunSummary[] }>("/api/runs"),
  run: (id: string) => get<RunSummary & { report?: RunReport; config?: any }>(`/api/runs/${id}`),
  trials: (id: string) => get<{ items: TrialResult[] }>(`/api/runs/${id}/trials`),
};

/** 订阅运行事件流（SSE）。返回关闭函数。 */
export function subscribeRun(
  runId: string,
  onEvent: (ev: RunEvent) => void,
  onEnd: () => void
): () => void {
  const source = new EventSource(`/api/runs/${runId}/events`);
  source.onmessage = (e) => {
    const ev = JSON.parse(e.data) as RunEvent & { type: string };
    if (ev.type === "stream_end") {
      source.close();
      onEnd();
      return;
    }
    onEvent(ev as RunEvent);
  };
  source.onerror = () => {
    // 网络瞬断时 EventSource 会自动重连；保持监听
  };
  return () => source.close();
}
