import { useRef } from 'react';
import { Cpu, Dna, FolderOpen, Play, ShieldCheck, ShieldAlert } from 'lucide-react';
import { useWorkspace } from '../../state/workspace';
import type { SystemLevel, ThresholdId } from '../../types/biocompulate';

const THRESHOLDS: readonly { id: ThresholdId; label: string; tip: string }[] = [
  { id: 'T1', label: 'T1 Low', tip: 'DNA 4-nt / 10 nM (~8 kT) vs Silicon 0.50 V' },
  { id: 'T2', label: 'T2 Med', tip: 'DNA 6-nt / 100 nM (~14 kT) vs Silicon 0.75 V' },
  { id: 'T3', label: 'T3 High', tip: 'DNA 7-nt / 1 µM (~16 kT) vs Silicon 1.00 V' },
];

const LEVELS: readonly { id: SystemLevel; label: string; tip: string }[] = [
  { id: 'L1', label: 'L1 Physics', tip: 'Intrinsic switching only (strictly isolated)' },
  { id: 'L2', label: 'L2 Device', tip: 'Fuel + thermal + optical vs CPU + RAM + clock' },
  { id: 'L3', label: 'L3 Lifecycle', tip: 'Includes single-use oligo synthesis vs amortized wafer fab' },
];

export function TopBar(): React.JSX.Element {
  const api = useWorkspace();
  const { state } = api;
  const fileRef = useRef<HTMLInputElement | null>(null);
  const busy = state.busy !== null;
  const sims = state.health?.simulators;
  const task1Ready = Boolean(sims?.bio_sqrt4 && sims?.silicon_sqrt4);
  const task2Ready = Boolean(sims?.bio_hampath && sims?.silicon_hampath);

  const safety = state.run?.safety;

  return (
    <div className="bc-topbar" role="toolbar" aria-label="Simulation controls">
      <div className="bc-topbar__group">
        <button
          type="button"
          className="bc-btn bc-btn--primary"
          disabled={busy || !state.backendOnline || !(task1Ready && task2Ready)}
          title={
            task1Ready && task2Ready
              ? 'Run Task 1 + Task 2 across T1, T2, T3 and seal with SHA-256'
              : 'Waiting for all 4 simulator kernels (Codex) & backend :8010'
          }
          onClick={() => void api.runFullSuite()}
        >
          <Play size={13} />
          Run Full Suite
        </button>
        <button
          type="button"
          className="bc-btn"
          disabled={busy || !state.backendOnline || !task1Ready}
          onClick={() => void api.runTask1()}
        >
          <Dna size={13} />
          Task 1: 4-Bit Sqrt
        </button>
        <button
          type="button"
          className="bc-btn"
          disabled={busy || !state.backendOnline || !task2Ready}
          onClick={() => void api.runTask2()}
        >
          <Cpu size={13} />
          Task 2: HamPath
        </button>
        <button
          type="button"
          className="bc-btn"
          disabled={busy}
          title="Load a sealed benchmark_run.json from disk"
          onClick={() => fileRef.current?.click()}
        >
          <FolderOpen size={13} />
          Open Run…
        </button>
        <input
          ref={fileRef}
          type="file"
          accept=".json,application/json"
          style={{ display: 'none' }}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void api.loadJsonFile(file);
            e.currentTarget.value = '';
          }}
        />
      </div>

      <span className="bc-topbar__sep" aria-hidden="true" />

      <div className="bc-topbar__group">
        <span className="bc-topbar__label">Threshold</span>
        <div className="bc-seg" role="group" aria-label="Driving-force threshold">
          {THRESHOLDS.map((t) => (
            <button
              key={t.id}
              type="button"
              title={t.tip}
              className={`bc-seg__item ${state.threshold === t.id ? 'bc-seg__item--active' : ''}`}
              onClick={() => api.setThreshold(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="bc-topbar__group">
        <span className="bc-topbar__label">Boundary</span>
        <div className="bc-seg" role="group" aria-label="System level boundary">
          {LEVELS.map((l) => (
            <button
              key={l.id}
              type="button"
              title={l.tip}
              className={`bc-seg__item ${state.level === l.id ? 'bc-seg__item--active' : ''}`}
              onClick={() => api.setLevel(l.id)}
            >
              {l.label}
            </button>
          ))}
        </div>
      </div>

      <div className="bc-topbar__right">
        <button
          type="button"
          className="bc-btn"
          onClick={() => api.setActiveTab('provenance')}
          title="Open Safety, Biosecurity & Synoch Honesty Audit"
        >
          {safety ? (
            safety.cleared ? (
              <>
                <ShieldCheck size={13} color="#1d8a35" />
                Safety {safety.passed_count}/{safety.checks.length}
              </>
            ) : (
              <>
                <ShieldAlert size={13} color="#d70015" />
                Blocked ({safety.failed_count})
              </>
            )
          ) : (
            <>
              <ShieldCheck size={13} color="#6e6e6e" />
              Safety & Audit
            </>
          )}
        </button>
      </div>
    </div>
  );
}
