import { useWorkspace } from '../../state/workspace';
import type { TabId } from '../../types/biocompulate';

const NAV_ITEMS: readonly { id: TabId; label: string; badge: string }[] = [
  { id: 'overview', label: 'Overview & Hypothesis', badge: 'Summary' },
  { id: 'circuits', label: 'Task 1 · 4-Bit Sqrt', badge: 'Bio vs Si' },
  { id: 'energy', label: 'Energy Matrix (T1–T3)', badge: 'L1/L2/L3' },
  { id: 'crossover', label: 'Task 2 · Crossover', badge: 'N=5..20' },
  { id: 'provenance', label: 'Safety, Honesty & Export', badge: 'SF / PII' },
];

export function Sidebar(): React.JSX.Element {
  const api = useWorkspace();
  const { state } = api;
  const host = state.run?.host ?? state.health?.host ?? null;

  return (
    <aside className="bc-sidebar" aria-label="Benchmark Explorer">
      <div className="bc-sidebar__section">
        <div className="bc-sidebar__heading">Study Views</div>
        {NAV_ITEMS.map((item) => {
          const active = state.activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`bc-sidebar__row ${active ? 'bc-sidebar__row--active' : ''}`}
              onClick={() => api.setActiveTab(item.id)}
            >
              <span>{item.label}</span>
              <span
                style={{
                  fontSize: 10,
                  opacity: active ? 0.9 : 0.65,
                  fontFamily: 'var(--sg-font-mono)',
                }}
              >
                {item.badge}
              </span>
            </button>
          );
        })}
      </div>

      <div className="bc-sidebar__section">
        <div className="bc-sidebar__heading">Sealed Runs (runs/)</div>
        {state.savedRuns.length === 0 ? (
          <div style={{ padding: '4px 6px', fontSize: 11, color: 'var(--sg-text-secondary)' }}>
            No sealed runs found yet. Run the suite or open a JSON report.
          </div>
        ) : (
          state.savedRuns.map((item) => {
            const active = state.run?.run_id === item.run_id;
            return (
              <button
                key={item.slug}
                type="button"
                className={`bc-sidebar__row ${active ? 'bc-sidebar__row--active' : ''}`}
                onClick={() => void api.loadSavedRun(item.slug)}
              >
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {item.slug}
                </span>
                <span style={{ fontSize: 10, fontFamily: 'var(--sg-font-mono)' }}>
                  {item.seal_verified ? 'SHA✓' : 'BAD'}
                </span>
              </button>
            );
          })
        )}
      </div>

      <div className="bc-sidebar__section">
        <div className="bc-sidebar__heading">Active Boundary</div>
        <div className="bc-sidebar__kv">
          <span>Threshold</span>
          <strong>{state.threshold}</strong>
        </div>
        <div className="bc-sidebar__kv">
          <span>System Level</span>
          <strong>{state.level} (Isolated)</strong>
        </div>
        <div className="bc-sidebar__kv">
          <span>Landauer (300 K)</span>
          <strong>2.87×10⁻²¹ J</strong>
        </div>
        <div className="bc-sidebar__kv">
          <span>DNA Buffer</span>
          <strong>23 °C · 12.5 mM Mg²⁺</strong>
        </div>
        {host ? (
          <>
            <div className="bc-sidebar__kv">
              <span>Host CPU</span>
              <strong>{host.cpu_model}</strong>
            </div>
            <div className="bc-sidebar__kv">
              <span>Powermetrics</span>
              <strong>{host.powermetrics_status === 'measured_sudo' ? 'Measured' : 'Unmeasured'}</strong>
            </div>
          </>
        ) : null}
      </div>

      <div className="bc-sidebar__caveat">
        <strong>Caveat (RUO):</strong> DNA circuits are simulated in-silico (SantaLucia NN + kinetics + stoichiometry). No wet-lab DNA assay was performed. Never compare metrics across L1, L2, and L3.
      </div>
    </aside>
  );
}
