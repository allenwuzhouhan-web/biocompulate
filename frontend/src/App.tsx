import { Component, useEffect } from 'react';
import type { ErrorInfo, ReactNode } from 'react';
import { WorkspaceProvider, useWorkspace } from './state/workspace';
import { TitleBar } from './components/chrome/TitleBar';
import { TopBar } from './components/chrome/TopBar';
import { Sidebar } from './components/chrome/Sidebar';
import { BottomBar } from './components/chrome/BottomBar';
import { OverviewView } from './components/views/OverviewView';
import { CircuitCompareView } from './components/views/CircuitCompareView';
import { EnergyMatrixView } from './components/views/EnergyMatrixView';
import { CrossoverView } from './components/views/CrossoverView';
import { ProvenanceSafetyView } from './components/views/ProvenanceSafetyView';
import type { TabId } from './types/biocompulate';

class ViewErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  override state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error): { error: Error } {
    return { error };
  }

  override componentDidCatch(_error: Error, _info: ErrorInfo): void {
    /* preserve SnapGene shell chrome */
  }

  override render(): ReactNode {
    if (this.state.error) {
      return (
        <div className="bc-view">
          <div className="bc-card">
            <div className="bc-card__title">View recovered from an error</div>
            <p className="bc-card__sub">{this.state.error.message}</p>
            <div>
              <button
                type="button"
                className="bc-btn bc-btn--primary"
                onClick={() => this.setState({ error: null })}
              >
                Reload View
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

function ActiveView({ tab }: { tab: TabId }): React.JSX.Element {
  switch (tab) {
    case 'overview':
      return <OverviewView />;
    case 'circuits':
      return <CircuitCompareView />;
    case 'energy':
      return <EnergyMatrixView />;
    case 'crossover':
      return <CrossoverView />;
    case 'provenance':
      return <ProvenanceSafetyView />;
  }
}

function Shell(): React.JSX.Element {
  const { state, clearError } = useWorkspace();

  useEffect(() => {
    const onContext = (e: MouseEvent): void => {
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.closest('pre'))) return;
      e.preventDefault();
    };
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === 'F12') {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener('contextmenu', onContext);
    window.addEventListener('keydown', onKey, true);
    return () => {
      window.removeEventListener('contextmenu', onContext);
      window.removeEventListener('keydown', onKey, true);
    };
  }, []);

  return (
    <div className="bc-app">
      <TitleBar />
      <div className="bc-app__body">
        <Sidebar />
        <div className="bc-app__workspace">
          <TopBar />
          <main className="bc-app__main">
            {state.error ? (
              <div className="bc-view" style={{ paddingBottom: 0 }}>
                <div className="bc-banner bc-banner--warn" style={{ justifyContent: 'space-between' }}>
                  <span>
                    <strong>Notice:</strong> {state.error}
                  </span>
                  <button type="button" className="bc-btn" onClick={clearError}>
                    Dismiss
                  </button>
                </div>
              </div>
            ) : null}
            <ViewErrorBoundary key={state.activeTab}>
              <ActiveView tab={state.activeTab} />
            </ViewErrorBoundary>
          </main>
          <BottomBar />
        </div>
      </div>
    </div>
  );
}

export function App(): React.JSX.Element {
  return (
    <WorkspaceProvider>
      <Shell />
    </WorkspaceProvider>
  );
}
