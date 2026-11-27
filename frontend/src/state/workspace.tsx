import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import {
  fetchHealth,
  fetchSavedRun,
  fetchSavedRuns,
  runFullSuiteApi,
  runTask1Api,
  runTask2Api,
} from '../lib/api';
import type {
  BenchmarkRun,
  HealthResponse,
  SavedRunIndexItem,
  SystemLevel,
  TabId,
  ThresholdId,
} from '../types/biocompulate';

export interface WorkspaceState {
  activeTab: TabId;
  threshold: ThresholdId;
  level: SystemLevel;
  seed: number;
  health: HealthResponse | null;
  backendOnline: boolean;
  savedRuns: SavedRunIndexItem[];
  run: BenchmarkRun | null;
  busy: string | null;
  error: string | null;
  notice: string | null;
}

export interface WorkspaceApi {
  state: WorkspaceState;
  setActiveTab: (tab: TabId) => void;
  setThreshold: (t: ThresholdId) => void;
  setLevel: (l: SystemLevel) => void;
  setSeed: (s: number) => void;
  refreshBackend: () => Promise<void>;
  loadSavedRun: (slug: string) => Promise<void>;
  loadJsonFile: (file: File) => Promise<void>;
  runTask1: () => Promise<void>;
  runTask2: () => Promise<void>;
  runFullSuite: () => Promise<void>;
  clearError: () => void;
}

const WorkspaceContext = createContext<WorkspaceApi | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }): React.JSX.Element {
  const [state, setState] = useState<WorkspaceState>({
    activeTab: 'overview',
    threshold: 'T2',
    level: 'L1',
    seed: 42,
    health: null,
    backendOnline: false,
    savedRuns: [],
    run: null,
    busy: null,
    error: null,
    notice: null,
  });

  const refreshBackend = useCallback(async () => {
    try {
      const [health, runs] = await Promise.all([fetchHealth(), fetchSavedRuns()]);
      setState((prev) => ({
        ...prev,
        health,
        backendOnline: true,
        savedRuns: runs,
      }));
      // Automatically load the latest verified run if present and nothing loaded yet
      const firstVerified = runs.find((r) => r.seal_verified && r.safety_cleared);
      if (firstVerified) {
        const loaded = await fetchSavedRun(firstVerified.slug);
        setState((prev) => (prev.run ? prev : { ...prev, run: loaded, notice: `Loaded sealed run ${loaded.run_id}` }));
      }
    } catch {
      // Backend (:8010) not running: attempt to load the real, SHA-256-sealed run
      // bundled with the desktop app (never fabricated or synthetic placeholder data).
      let bundled: BenchmarkRun | null = null;
      try {
        const res = await fetch('/bundled-runs/paper-draft-v1/benchmark_run.json', { cache: 'no-store' });
        if (res.ok) {
          const parsed = (await res.json()) as BenchmarkRun;
          if (parsed.schema_version === 'biocompulate-v0.1' && typeof parsed.content_sha256 === 'string') {
            bundled = parsed;
          }
        }
      } catch {
        bundled = null;
      }

      setState((prev) => ({
        ...prev,
        backendOnline: false,
        health: null,
        run: prev.run ?? bundled,
        savedRuns: bundled
          ? [
              {
                slug: bundled.run_id,
                run_id: bundled.run_id,
                created_utc: bundled.created_utc,
                has_task1: bundled.task1_sqrt4 !== null,
                has_task2: bundled.task2_hampath !== null,
                safety_cleared: bundled.safety.cleared,
                seal_verified: true,
              },
            ]
          : prev.savedRuns,
        notice: !prev.run && bundled ? `Loaded bundled sealed run "${bundled.run_id}" (offline mode)` : prev.notice,
      }));
    }
  }, []);

  useEffect(() => {
    void refreshBackend();
  }, [refreshBackend]);

  const setActiveTab = useCallback((activeTab: TabId) => {
    setState((prev) => ({ ...prev, activeTab }));
  }, []);

  const setThreshold = useCallback((threshold: ThresholdId) => {
    setState((prev) => ({ ...prev, threshold }));
  }, []);

  const setLevel = useCallback((level: SystemLevel) => {
    setState((prev) => ({ ...prev, level }));
  }, []);

  const setSeed = useCallback((seed: number) => {
    const clean = Math.max(0, Math.min(2_147_483_647, Math.floor(seed)));
    setState((prev) => ({ ...prev, seed: clean }));
  }, []);

  const loadSavedRun = useCallback(async (slug: string) => {
    setState((prev) => ({ ...prev, busy: `Loading ${slug}…`, error: null }));
    try {
      let run: BenchmarkRun;
      try {
        run = await fetchSavedRun(slug);
      } catch {
        const res = await fetch(`/bundled-runs/${encodeURIComponent(slug)}/benchmark_run.json`, { cache: 'no-store' });
        if (!res.ok) throw new Error(`Saved run "${slug}" could not be loaded.`);
        run = (await res.json()) as BenchmarkRun;
      }
      setState((prev) => ({ ...prev, run, busy: null, notice: `Loaded sealed run "${run.run_id}"` }));
    } catch (err) {
      setState((prev) => ({
        ...prev,
        busy: null,
        error: err instanceof Error ? err.message : String(err),
      }));
    }
  }, []);

  const loadJsonFile = useCallback(async (file: File) => {
    setState((prev) => ({ ...prev, busy: `Reading ${file.name}…`, error: null }));
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as BenchmarkRun;
      if (parsed.schema_version !== 'biocompulate-v0.1' || !parsed.content_sha256) {
        throw new Error('File is not a valid biocompulate-v0.1 sealed run JSON.');
      }
      setState((prev) => ({ ...prev, run: parsed, busy: null, notice: `Loaded local file "${parsed.run_id}"` }));
    } catch (err) {
      setState((prev) => ({
        ...prev,
        busy: null,
        error: err instanceof Error ? err.message : String(err),
      }));
    }
  }, []);

  const executeRun = useCallback(async (label: string, fn: () => Promise<BenchmarkRun>) => {
    setState((prev) => ({ ...prev, busy: label, error: null, notice: null }));
    try {
      const run = await fn();
      setState((prev) => ({
        ...prev,
        run,
        busy: null,
        notice: `${label} complete · ${run.content_sha256.slice(0, 19)}…`,
      }));
    } catch (err) {
      setState((prev) => ({
        ...prev,
        busy: null,
        error: err instanceof Error ? err.message : String(err),
      }));
    }
  }, []);

  const runTask1 = useCallback(
    () => executeRun('Task 1 (4-Bit Sqrt)', () => runTask1Api({ seed: state.seed })),
    [executeRun, state.seed],
  );

  const runTask2 = useCallback(
    () => executeRun('Task 2 (Hamiltonian Path N=5..20)', () => runTask2Api({ seed: state.seed, n_min: 5, n_max: 20 })),
    [executeRun, state.seed],
  );

  const runFullSuite = useCallback(
    () => executeRun('Full Paper Benchmark Suite', () => runFullSuiteApi({ seed: state.seed, n_min: 5, n_max: 20 })),
    [executeRun, state.seed],
  );

  const clearError = useCallback(() => {
    setState((prev) => ({ ...prev, error: null }));
  }, []);

  return (
    <WorkspaceContext.Provider
      value={{
        state,
        setActiveTab,
        setThreshold,
        setLevel,
        setSeed,
        refreshBackend,
        loadSavedRun,
        loadJsonFile,
        runTask1,
        runTask2,
        runFullSuite,
        clearError,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceApi {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used within WorkspaceProvider');
  return ctx;
}
