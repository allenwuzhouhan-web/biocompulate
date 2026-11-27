import { FlaskConical } from 'lucide-react';
import { useWorkspace } from '../../state/workspace';

export function TitleBar(): React.JSX.Element {
  const { state } = useWorkspace();
  const docLabel = state.run ? `${state.run.run_id}.biocomp.json` : 'Untitled Comparative Benchmark';

  return (
    <header className="bc-titlebar">
      <div className="bc-titlebar__lead">
        <span className="bc-titlebar__lights" aria-hidden="true">
          <span className="bc-titlebar__light bc-titlebar__light--close" />
          <span className="bc-titlebar__light bc-titlebar__light--min" />
          <span className="bc-titlebar__light bc-titlebar__light--zoom" />
        </span>
        <span className="bc-titlebar__brand">Biocompulate</span>
      </div>
      <div className="bc-titlebar__tab" title={docLabel}>
        <FlaskConical size={13} strokeWidth={1.7} color="#0068f5" />
        <span>{docLabel}</span>
      </div>
      <div className="bc-titlebar__right">
        <span>Article 1 · Bio (DNA) vs. Silicon (CMOS)</span>
        <span className={state.backendOnline ? 'bc-pill bc-pill--ok' : 'bc-pill bc-pill--warn'}>
          {state.backendOnline ? '● Python :8010' : '○ Offline (File Mode)'}
        </span>
      </div>
    </header>
  );
}
