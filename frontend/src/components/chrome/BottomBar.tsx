import { useWorkspace } from '../../state/workspace';
import type { TabId } from '../../types/biocompulate';

const VIEW_TABS: readonly { id: TabId; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'circuits', label: 'Circuits (Task 1)' },
  { id: 'energy', label: 'Energy Matrix' },
  { id: 'crossover', label: 'Crossover (Task 2)' },
  { id: 'provenance', label: 'Safety & Export' },
];

export function BottomBar(): React.JSX.Element {
  const api = useWorkspace();
  const { state } = api;

  const statusParts: string[] = [];
  if (state.busy) statusParts.push(`Running: ${state.busy}`);
  else if (state.notice) statusParts.push(state.notice);
  statusParts.push(`Set Point ${state.threshold}`);
  statusParts.push(`Boundary ${state.level} (Non-Mixing)`);
  if (state.run) {
    statusParts.push(`Seed ${state.run.seed}`);
    statusParts.push(state.run.content_sha256.slice(0, 19) + '…');
  }

  return (
    <footer className="bc-bottombar">
      <div className="bc-viewtabs" role="tablist" aria-label="Biocompulate Views">
        {VIEW_TABS.map((tab) => {
          const active = state.activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              className={`bc-viewtab ${active ? 'bc-viewtab--active' : ''}`}
              onClick={() => api.setActiveTab(tab.id)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div className="bc-readout" aria-live="polite">
        {statusParts.join(' · ')}
      </div>
    </footer>
  );
}
