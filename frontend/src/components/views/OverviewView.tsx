import { useWorkspace } from '../../state/workspace';
import {
  fmtEnergy,
  fmtMassGrams,
  fmtPercent,
  fmtTime,
  provenanceClass,
  provenanceLabel,
} from '../../lib/format';
import type { ThresholdId } from '../../types/biocompulate';

const THRESHOLD_INFO: Record<ThresholdId, { bio: string; si: string }> = {
  T1: { bio: '4-nt toehold · 10 nM fuel (~8 kT)', si: '0.50 V near-threshold · 0.2 fF' },
  T2: { bio: '6-nt toehold · 100 nM fuel (~14 kT)', si: '0.75 V nominal · 0.2 fF' },
  T3: { bio: '7-nt toehold · 1 µM fuel (~16 kT)', si: '1.00 V full swing · 0.2 fF' },
};

export function OverviewView(): React.JSX.Element {
  const { state, setActiveTab } = useWorkspace();
  const { run, threshold, level } = state;

  if (!run) {
    const sims = state.health?.simulators;
    return (
      <div className="bc-view">
        <div className="bc-banner bc-banner--info">
          <span>
            <strong>Article 1 Comparative Workspace (Bio vs. Silicon):</strong> No sealed benchmark run is loaded yet. Per Synoch honesty rules, Biocompulate never displays placeholder or fabricated measurements.
          </span>
        </div>

        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Simulator Kernel Status</div>
              <div className="bc-card__sub">Start Python backend on :8010 or click &ldquo;Open Run…&rdquo; to inspect a sealed JSON report.</div>
            </div>
            <span className="bc-pill">Landauer 300 K = 2.87×10⁻²¹ J/bit</span>
          </div>
          <div className="bc-grid-4">
            <div className="bc-kpi">
              <span className="bc-kpi__label">Task 1 Bio (Seesaw 4-Bit Sqrt)</span>
              <span className="bc-kpi__val">{sims?.bio_sqrt4 ? 'Ready' : 'Pending'}</span>
              <span className="bc-kpi__meta">Qian &amp; Winfree (2011) · ~130 strands</span>
            </div>
            <div className="bc-kpi">
              <span className="bc-kpi__label">Task 1 Silicon (CMOS Netlist)</span>
              <span className="bc-kpi__val">{sims?.silicon_sqrt4 ? 'Ready' : 'Pending'}</span>
              <span className="bc-kpi__meta">C·V² (0.2 fF) + host timing</span>
            </div>
            <div className="bc-kpi">
              <span className="bc-kpi__label">Task 2 Bio (Adleman HamPath)</span>
              <span className="bc-kpi__val">{sims?.bio_hampath ? 'Ready' : 'Pending'}</span>
              <span className="bc-kpi__meta">N = 5..20 · mass ceiling</span>
            </div>
            <div className="bc-kpi">
              <span className="bc-kpi__label">Task 2 Silicon (BF + Held-Karp)</span>
              <span className="bc-kpi__val">{sims?.silicon_hampath ? 'Ready' : 'Pending'}</span>
              <span className="bc-kpi__meta">O(N!) + O(N²·2ᴺ) crossover</span>
            </div>
          </div>
        </div>

        <div className="bc-card">
          <div className="bc-card__head">
            <div className="bc-card__title">Experimental Design (T1–T3 × L1–L3 Non-Mixing Matrix)</div>
          </div>
          <div className="bc-table-wrap">
            <table className="bc-table">
              <thead>
                <tr>
                  <th>Threshold</th>
                  <th>Bio (DNA) Driving Force</th>
                  <th>Silicon (CMOS) Driving Force</th>
                </tr>
              </thead>
              <tbody>
                {(['T1', 'T2', 'T3'] as ThresholdId[]).map((tid) => (
                  <tr key={tid}>
                    <td><strong>{tid}</strong></td>
                    <td className="bc-mono">{THRESHOLD_INFO[tid].bio}</td>
                    <td className="bc-mono">{THRESHOLD_INFO[tid].si}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  const t1 = run.task1_sqrt4?.by_threshold[threshold] ?? null;
  const t2Points = run.task2_hampath?.by_threshold[threshold] ?? null;
  const t2Cross = run.task2_hampath?.crossovers.filter(
    (c) => c.threshold === threshold && c.level === level,
  ) ?? [];

  const bioT1 = t1?.bio_levels[level] ?? null;
  const siT1 = t1?.silicon_levels[level] ?? null;
  const cmpT1 = t1?.comparisons[level] ?? null;

  return (
    <div className="bc-view">
      <div className="bc-banner bc-banner--warn">
        <span>
          <strong>Scientific Caveat:</strong> {run.caveat}
        </span>
      </div>

      <div className="bc-grid-4">
        <div className="bc-kpi">
          <span className="bc-kpi__label">Active Slice (Strictly Same-Level)</span>
          <span className="bc-kpi__val">{threshold} · {level}</span>
          <span className="bc-kpi__meta">{THRESHOLD_INFO[threshold].bio}</span>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">Task 1 Winner ({level} Energy)</span>
          <span className="bc-kpi__val">
            {cmpT1 ? (cmpT1.energy_winner === 'silicon_cmos' ? 'Silicon' : cmpT1.energy_winner === 'bio_dna' ? 'Bio (DNA)' : cmpT1.energy_winner) : 'Not Run'}
          </span>
          <span className="bc-kpi__meta">{cmpT1 ? cmpT1.summary : 'Run Task 1 to populate'}</span>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">Safety &amp; Biosecurity</span>
          <span className="bc-kpi__val" style={{ color: run.safety.cleared ? 'var(--ok)' : 'var(--bad)' }}>
            {run.safety.cleared ? `Cleared (${run.safety.passed_count}/${run.safety.checks.length})` : 'Blocked'}
          </span>
          <span className="bc-kpi__meta">{run.safety.oligo_count_screened} synthetic oligos screened</span>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">Content Seal (SHA-256)</span>
          <span className="bc-kpi__val" style={{ fontSize: 12 }}>{run.content_sha256.slice(0, 18)}…</span>
          <span className="bc-kpi__meta">Zero-PII: {run.honesty_audit.zero_pii_verified ? 'Verified' : 'Failed'}</span>
        </div>
      </div>

      {t1 && bioT1 && siT1 ? (
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Task 1 · 4-Bit Floor Square Root @ {threshold} / {level}</div>
              <div className="bc-card__sub">Sequential digital logic — silicon home turf ({t1.bio_strand_count} DNA strands vs {t1.silicon_gate_count} CMOS gates)</div>
            </div>
            <button type="button" className="bc-btn" onClick={() => setActiveTab('circuits')}>
              Inspect Circuits →
            </button>
          </div>
          <div className="bc-table-wrap">
            <table className="bc-table">
              <thead>
                <tr>
                  <th>Substrate</th>
                  <th className="num">Energy / op</th>
                  <th className="num">Time to Solution</th>
                  <th className="num">Energy to Solution</th>
                  <th className="num">Error Rate</th>
                  <th className="num">EDP (J·s)</th>
                  <th>Provenance</th>
                </tr>
              </thead>
              <tbody>
                {[
                  { name: 'Bio (DNA Seesaw)', m: bioT1, pill: 'bc-pill bc-pill--bio' },
                  { name: 'Silicon (CMOS Netlist)', m: siT1, pill: 'bc-pill bc-pill--si' },
                ].map(({ name, m, pill }) => (
                  <tr key={name}>
                    <td><span className={pill}>{name}</span></td>
                    <td className="num">{fmtEnergy(m.energy_per_op_j.value)}</td>
                    <td className="num">{fmtTime(m.time_to_solution_s.value)}</td>
                    <td className="num">{fmtEnergy(m.energy_to_solution_j.value)}</td>
                    <td className="num">{fmtPercent(m.error_rate.value)}</td>
                    <td className="num">{m.energy_delay_product_js.value?.toExponential(2) ?? 'Unmeasured'}</td>
                    <td><span className={provenanceClass(m.energy_to_solution_j.provenance)}>{provenanceLabel(m.energy_to_solution_j.provenance)}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {t2Points && t2Points.length > 0 ? (
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Task 2 · Hamiltonian Path Crossover &amp; Physical Mass Ceiling @ {threshold} / {level}</div>
              <div className="bc-card__sub">Parallel combinatorial search (N = {run.task2_hampath?.n_min}..{run.task2_hampath?.n_max})</div>
            </div>
            <button type="button" className="bc-btn" onClick={() => setActiveTab('crossover')}>
              Open Crossover Curves →
            </button>
          </div>
          <div className="bc-grid-2">
            {t2Cross.map((c) => (
              <div key={`${c.silicon_algorithm}-${c.level}`} className="bc-kpi">
                <span className="bc-kpi__label">
                  DNA vs {c.silicon_algorithm === 'brute_force' ? 'Silicon Brute-Force O(N!)' : 'Silicon Held-Karp DP O(N²·2ᴺ)'}
                </span>
                <span className="bc-kpi__val">
                  Energy N* = {c.crossover_energy_n ?? 'None'} · Bench Wall N = {c.dna_bench_mass_wall_n ?? 'None'}
                </span>
                <span className="bc-kpi__meta">{c.interpretation}</span>
              </div>
            ))}
          </div>
          <div className="bc-kpi__meta">
            Max modeled DNA mass at N={t2Points[t2Points.length - 1]?.n_nodes}:{' '}
            <strong>{fmtMassGrams(t2Points[t2Points.length - 1]?.bio_dna_mass_g)}</strong>
          </div>
        </div>
      ) : null}
    </div>
  );
}
