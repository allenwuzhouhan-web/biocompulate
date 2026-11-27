/** Hardened API client for the local Biocompulate FastAPI server (:8010). */
import type {
  BenchmarkRun,
  HealthResponse,
  SavedRunIndexItem,
  ThresholdId,
} from '../types/biocompulate';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });
  const text = await res.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    throw new Error(`Invalid JSON from ${url} (HTTP ${res.status})`);
  }
  if (!res.ok) {
    const detail =
      typeof parsed === 'object' && parsed !== null && 'detail' in parsed
        ? String((parsed as { detail: unknown }).detail)
        : `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return parsed as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/health');
}

export async function fetchSavedRuns(): Promise<SavedRunIndexItem[]> {
  const data = await requestJson<{ runs: SavedRunIndexItem[] }>('/api/runs');
  return data.runs;
}

export async function fetchSavedRun(slug: string): Promise<BenchmarkRun> {
  return requestJson<BenchmarkRun>(`/api/runs/${encodeURIComponent(slug)}`);
}

export async function runTask1Api(params: {
  thresholds?: ThresholdId[];
  seed?: number;
  ssa_shots?: number;
}): Promise<BenchmarkRun> {
  return requestJson<BenchmarkRun>('/api/run/task1', {
    method: 'POST',
    body: JSON.stringify(params),
  });
}

export async function runTask2Api(params: {
  thresholds?: ThresholdId[];
  n_min?: number;
  n_max?: number;
  seed?: number;
}): Promise<BenchmarkRun> {
  return requestJson<BenchmarkRun>('/api/run/task2', {
    method: 'POST',
    body: JSON.stringify(params),
  });
}

export async function runFullSuiteApi(params: {
  thresholds?: ThresholdId[];
  n_min?: number;
  n_max?: number;
  seed?: number;
  ssa_shots?: number;
}): Promise<BenchmarkRun> {
  return requestJson<BenchmarkRun>('/api/run/full', {
    method: 'POST',
    body: JSON.stringify(params),
  });
}
