/**
 * OWNER: Claude Code (see biocompulate/scratch/claude-brief.md).
 * Biosecurity & Security Checklist (SF01-SF09 / SEC01-SEC02), Synoch Honesty Audit
 * (provenance breakdown, unmeasured items, disclosed failures), and CSV/JSON/LaTeX exporter.
 * Every exported value is read from `state.run`; nothing is synthesized.
 */
import { useMemo, useState } from 'react';
import { useWorkspace } from '../../state/workspace';
import { downloadTextFile, provenanceClass, provenanceLabel } from '../../lib/format';
import type {
  BenchmarkRun,
  LevelMetrics,
  ProvenanceTag,
  SafetyCheckItem,
  SystemLevel,
  ThresholdId,
} from '../../types/biocompulate';

const THRESHOLDS: ThresholdId[] = ['T1', 'T2', 'T3'];
const LEVELS: SystemLevel[] = ['L1', 'L2', 'L3'];
const PROVENANCE_TAGS: ProvenanceTag[] = ['simulated', 'measured_host', 'analytical', 'cited_literature', 'unmeasured'];

const PILLAR_LABEL: Record<SafetyCheckItem['pillar'], string> = {
  biosecurity: 'Biosecurity',
  biosafety: 'Biosafety',
  security_privacy: 'Security & Privacy',
  provenance: 'Provenance',
};

const isProvenanceTag = (k: string): k is ProvenanceTag => (PROVENANCE_TAGS as string[]).includes(k);
const safeFileStem = (s: string): string => s.replace(/[^A-Za-z0-9._-]+/g, '_').slice(0, 120) || 'benchmark_run';

/* ───────────────────────── CSV ───────────────────────── */

function csvCell(v: unknown): string {
  if (v === null || v === undefined) return '';
  const s = typeof v === 'number' ? (Number.isFinite(v) ? String(v) : '') : String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const csvRow = (cells: unknown[]): string => cells.map(csvCell).join(',');

const METRIC_KEYS = [
  'energy_per_op_j',
  'time_to_solution_s',
  'energy_to_solution_j',
  'error_rate',
  'energy_delay_product_js',
] as const;

function metricLines(prefix: unknown[], m: LevelMetrics): string[] {
  return METRIC_KEYS.map((k) =>
    csvRow([...prefix, k, m[k].value, m[k].unit, m[k].provenance, m[k].formula_or_source, m.operations_count, m.landauer_ratio]),
  );
}

function buildTask1Csv(run: BenchmarkRun): string {
  const lines = [
    csvRow(['run_id', 'content_sha256', 'threshold', 'level', 'substrate', 'metric', 'value', 'unit', 'provenance', 'formula_or_source', 'operations_count', 'landauer_ratio']),
  ];
  const t1 = run.task1_sqrt4;
  if (!t1) return lines.join('\n');
  for (const t of THRESHOLDS) {
    const r = t1.by_threshold[t];
    if (!r) continue;
    for (const l of LEVELS) {
      lines.push(...metricLines([run.run_id, run.content_sha256, t, l, 'bio_dna'], r.bio_levels[l]));
      lines.push(...metricLines([run.run_id, run.content_sha256, t, l, 'silicon_cmos'], r.silicon_levels[l]));
    }
  }
  return lines.join('\n');
}

function buildTask1TraceCsv(run: BenchmarkRun): string {
  const lines = [
    csvRow([
      'run_id', 'threshold', 'x', 'expected_sqrt', 'bio_decoded_sqrt', 'bio_correct', 'bio_on_min_x', 'bio_off_max_x',
      'bio_completion_s', 'silicon_decoded_sqrt', 'silicon_correct', 'silicon_gate_switches',
    ]),
  ];
  const t1 = run.task1_sqrt4;
  if (!t1) return lines.join('\n');
  for (const t of THRESHOLDS) {
    const r = t1.by_threshold[t];
    if (!r) continue;
    for (const tr of [...r.input_traces].sort((a, b) => a.x - b.x)) {
      lines.push(
        csvRow([
          run.run_id, t, tr.x, tr.expected_sqrt, tr.bio_decoded_sqrt, tr.bio_correct, tr.bio_on_min_x, tr.bio_off_max_x,
          tr.bio_completion_s, tr.silicon_decoded_sqrt, tr.silicon_correct, tr.silicon_gate_switches,
        ]),
      );
    }
  }
  return lines.join('\n');
}

function buildTask2Csv(run: BenchmarkRun): string {
  const lines = [
    csvRow([
      'run_id', 'content_sha256', 'threshold', 'level', 'n_nodes', 'edge_count', 'system', 'completed', 'cap_reason',
      'bio_dna_mass_g', 'bio_exceeds_bench_mass', 'bio_exceeds_earth_mass', 'metric', 'value', 'unit', 'provenance', 'formula_or_source',
    ]),
  ];
  const t2 = run.task2_hampath;
  if (!t2) return lines.join('\n');
  for (const t of THRESHOLDS) {
    const pts = t2.by_threshold[t];
    if (!pts) continue;
    for (const p of [...pts].sort((a, b) => a.n_nodes - b.n_nodes)) {
      const systems: { id: string; levels: Record<SystemLevel, LevelMetrics>; completed: boolean; cap: string | null }[] = [
        { id: 'bio_dna', levels: p.bio_levels, completed: true, cap: null },
        { id: 'silicon_held_karp_dp', levels: p.silicon_dp_levels, completed: p.silicon_dp_completed, cap: null },
        { id: 'silicon_brute_force', levels: p.silicon_bf_levels, completed: p.silicon_bf_completed, cap: p.silicon_bf_cap_reason },
      ];
      for (const l of LEVELS) {
        for (const s of systems) {
          const m = s.levels[l];
          for (const k of METRIC_KEYS) {
            lines.push(
              csvRow([
                run.run_id, run.content_sha256, t, l, p.n_nodes, p.edge_count, s.id, s.completed, s.cap,
                p.bio_dna_mass_g, p.bio_exceeds_bench_mass, p.bio_exceeds_earth_mass,
                k, m[k].value, m[k].unit, m[k].provenance, m[k].formula_or_source,
              ]),
            );
          }
        }
      }
    }
  }
  return lines.join('\n');
}

/* ───────────────────────── LaTeX (booktabs) ───────────────────────── */

function texEscape(s: string): string {
  return s
    .replace(/\\/g, '\\textbackslash{}')
    .replace(/([&%$#_{}])/g, '\\$1')
    .replace(/~/g, '\\textasciitilde{}')
    .replace(/\^/g, '\\textasciicircum{}');
}

function texNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '---';
  if (v === 0) return '$0$';
  const [mant, exp] = v.toExponential(digits).split('e');
  const e = Number(exp);
  return e === 0 ? `$${mant}$` : `$${mant}\\times10^{${e}}$`;
}

const TEX_PROV: Record<ProvenanceTag, string> = {
  simulated: 'S',
  measured_host: 'M',
  analytical: 'A',
  cited_literature: 'C',
  unmeasured: 'U',
};

function buildLatex(run: BenchmarkRun, level: SystemLevel, threshold: ThresholdId): string {
  const out: string[] = [];
  const seal = run.content_sha256;
  out.push('% Requires \\usepackage{booktabs}');
  out.push(`% Generated by Biocompulate Studio from sealed run ${run.run_id} (${run.created_utc})`);
  const t1 = run.task1_sqrt4;
  if (t1) {
    out.push('\\begin{table}[t]');
    out.push('  \\centering\\small');
    out.push(
      `  \\caption{Task 1 (4-bit $\\lfloor\\sqrt{x}\\rfloor$): Bio (DNA seesaw) vs.\\ Silicon (CMOS) at system level ${level} only (${level}$\\leftrightarrow$${level}).}`,
    );
    out.push(`  \\label{tab:task1-${level.toLowerCase()}}`);
    out.push('  \\begin{tabular}{llrrrrrrc}');
    out.push('    \\toprule');
    out.push('    Thr. & Substrate & $E$/op (J) & $t$ (s) & $E_\\mathrm{sol}$ (J) & Error & EDP (J$\\cdot$s) & $\\times$Landauer & Prov. \\\\');
    out.push('    \\midrule');
    THRESHOLDS.forEach((t, ti) => {
      const r = t1.by_threshold[t];
      if (!r) return;
      if (ti > 0 && out[out.length - 1] !== '    \\midrule') out.push('    \\addlinespace');
      ([['Bio DNA', r.bio_levels[level]], ['Silicon CMOS', r.silicon_levels[level]]] as [string, LevelMetrics][]).forEach(([name, m]) => {
        const err = m.error_rate.value === null ? '---' : `$${(m.error_rate.value * 100).toFixed(2)}\\%$`;
        out.push(
          `    ${t} & ${name} & ${texNum(m.energy_per_op_j.value)} & ${texNum(m.time_to_solution_s.value)} & ${texNum(m.energy_to_solution_j.value)} & ${err} & ${texNum(m.energy_delay_product_js.value)} & ${texNum(m.landauer_ratio)} & ${TEX_PROV[m.energy_per_op_j.provenance]} \\\\`,
        );
      });
    });
    out.push('    \\bottomrule');
    out.push('  \\end{tabular}');
    out.push('  \\par\\smallskip\\footnotesize');
    out.push(
      `  Prov.: S = simulated, M = measured on host, A = analytical, C = cited literature, U = unmeasured (---). Landauer limit $k_BT\\ln 2 = ${texNum(run.constants.landauer_j_per_bit_300k).slice(1, -1)}$\\,J/bit at 300\\,K.`,
    );
    out.push(`  In-silico results: ${texEscape(run.caveat)} ${texEscape(run.ruo_notice)}`);
    out.push(`  SHA-256 content seal: \\texttt{${seal}}.`);
    out.push('\\end{table}');
  }
  const t2 = run.task2_hampath;
  if (t2) {
    const cross = t2.crossovers.filter((c) => c.level === level);
    out.push('');
    out.push('\\begin{table}[t]');
    out.push('  \\centering\\small');
    out.push(
      `  \\caption{Task 2 (Hamiltonian path, $N=${t2.n_min}..${t2.n_max}$): smallest $N$ where Bio beats Silicon at level ${level} only, and DNA mass walls.}`,
    );
    out.push(`  \\label{tab:task2-${level.toLowerCase()}}`);
    out.push('  \\begin{tabular}{llrrrrr}');
    out.push('    \\toprule');
    out.push('    Thr. & Silicon algorithm & $N^*_E$ & $N^*_t$ & $N^*_\\mathrm{EDP}$ & $N_{>1\\,\\mathrm{g}}$ & $N_{>M_\\oplus}$ \\\\');
    out.push('    \\midrule');
    const nv = (v: number | null) => (v === null ? '---' : String(v));
    for (const t of THRESHOLDS) {
      for (const c of cross.filter((x) => x.threshold === t)) {
        out.push(
          `    ${t} & ${c.silicon_algorithm === 'brute_force' ? 'Brute force $O(N!)$' : 'Held--Karp DP $O(N^2 2^N)$'} & ${nv(c.crossover_energy_n)} & ${nv(c.crossover_time_n)} & ${nv(c.crossover_edp_n)} & ${nv(c.dna_bench_mass_wall_n)} & ${nv(c.dna_earth_mass_wall_n)} \\\\`,
        );
      }
    }
    out.push('    \\bottomrule');
    out.push('  \\end{tabular}');
    out.push('  \\par\\smallskip\\footnotesize');
    out.push(`  --- = no crossover / wall within the simulated range. In-silico results only. SHA-256 content seal: \\texttt{${seal}}.`);
    out.push('\\end{table}');
  }
  if (!t1 && !t2) out.push('% This run contains neither Task 1 nor Task 2 results; no table generated.');
  out.push(`% Active toolbar threshold when exported: ${threshold}`);
  return out.join('\n');
}

/* ───────────────────────── View ───────────────────────── */

function statusPill(status: SafetyCheckItem['status']): React.JSX.Element {
  const cls = status === 'pass' ? 'bc-pill bc-pill--ok' : status === 'warn' ? 'bc-pill bc-pill--warn' : 'bc-pill bc-pill--bad';
  return <span className={cls}>{status}</span>;
}

function FlagPill({ ok, label }: { ok: boolean; label: string }): React.JSX.Element {
  return <span className={ok ? 'bc-pill bc-pill--ok' : 'bc-pill bc-pill--bad'}>{ok ? '✓' : '✗'} {label}</span>;
}

export function ProvenanceSafetyView(): React.JSX.Element {
  const { state } = useWorkspace();
  const { run, level, threshold } = state;
  const [copyStatus, setCopyStatus] = useState<string | null>(null);

  const latex = useMemo(() => (run ? buildLatex(run, level, threshold) : ''), [run, level, threshold]);

  if (!run) {
    return (
      <div className="bc-view">
        <div className="bc-card">
          <div className="bc-empty">
            <strong>No sealed run loaded</strong>
            <span>Run a benchmark from the toolbar or use “Open Run…” to inspect safety checks, the honesty audit, and paper exports.</span>
            <span className="bc-kpi__meta">Per Synoch honesty rules, no placeholder checks or exports are generated.</span>
          </div>
        </div>
      </div>
    );
  }

  const stem = safeFileStem(run.run_id);
  const { safety, honesty_audit: audit } = run;
  const provEntries = Object.entries(audit.provenance_counts);
  const totalProv = provEntries.reduce((a, [, n]) => a + n, 0);

  const copyLatex = async () => {
    try {
      await navigator.clipboard.writeText(latex);
      setCopyStatus('Copied to clipboard');
    } catch {
      setCopyStatus('Clipboard unavailable — use Download .tex');
    }
  };

  return (
    <div className="bc-view">
      {/* Caveat & RUO */}
      <div className="bc-banner bc-banner--warn">
        <span>
          <strong>Scientific Caveat:</strong> {run.caveat}
          <br />
          <strong>RUO:</strong> {run.ruo_notice}
        </span>
      </div>

      {/* Safety checklist */}
      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">Biosecurity &amp; Security Checklist · {safety.policy_version}</div>
            <div className="bc-card__sub">
              {safety.oligo_count_screened} synthetic oligos screened · {safety.passed_count} pass · {safety.warn_count} warn · {safety.failed_count} fail
            </div>
          </div>
          <span className={safety.cleared ? 'bc-pill bc-pill--ok' : 'bc-pill bc-pill--bad'}>{safety.cleared ? 'Cleared' : 'Blocked'}</span>
        </div>
        {safety.checks.length === 0 ? (
          <div className="bc-empty">
            <strong>No safety checks recorded</strong>
            <span>This run's safety report contains no check items.</span>
          </div>
        ) : (
          <div className="bc-table-wrap">
            <table className="bc-table">
              <thead>
                <tr>
                  <th>Pillar</th>
                  <th>Rule ID</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th>Measured</th>
                  <th>Limit</th>
                </tr>
              </thead>
              <tbody>
                {safety.checks.map((c) => (
                  <tr key={c.id}>
                    <td>{PILLAR_LABEL[c.pillar] ?? c.pillar}</td>
                    <td className="bc-mono">{c.id}</td>
                    <td>{c.title}</td>
                    <td>{statusPill(c.status)}</td>
                    <td className="bc-mono">{c.measured}</td>
                    <td className="bc-mono">{c.limit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Honesty audit */}
      <div className="bc-grid-2">
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Synoch Honesty Audit</div>
              <div className="bc-card__sub">Provenance of every reported metric ({totalProv} tagged values)</div>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <FlagPill ok={audit.non_mixing_levels_enforced} label="Non-mixing L1/L2/L3" />
            <FlagPill ok={audit.landauer_floor_checked} label="Landauer floor checked" />
            <FlagPill ok={audit.zero_pii_verified} label="Zero PII" />
          </div>
          {provEntries.length === 0 ? (
            <span className="bc-kpi__meta">No provenance counts recorded in this run.</span>
          ) : (
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {provEntries.map(([tag, n]) =>
                isProvenanceTag(tag) ? (
                  <span key={tag} className={provenanceClass(tag)}>
                    {provenanceLabel(tag)} · {n}
                  </span>
                ) : (
                  <span key={tag} className="bc-pill">
                    {tag} · {n}
                  </span>
                ),
              )}
            </div>
          )}
          <div className="bc-kpi">
            <span className="bc-kpi__label">Host</span>
            <span className="bc-kpi__meta">
              {run.host.platform} · {run.host.architecture} · {run.host.cpu_model} · {run.host.logical_cores} cores · {run.host.memory_gb} GB · Python{' '}
              {run.host.python_version}
            </span>
            <span className="bc-kpi__meta">
              Power telemetry:{' '}
              <span className={run.host.powermetrics_status === 'measured_sudo' ? 'bc-pill bc-pill--ok' : 'bc-pill bc-pill--bad'}>
                {run.host.powermetrics_status}
              </span>
            </span>
          </div>
        </div>
        <div className="bc-card">
          <div className="bc-card__head">
            <div className="bc-card__title">Unmeasured &amp; Disclosed Limits</div>
          </div>
          <div>
            <div className="bc-kpi__label">Unmeasured items ({audit.unmeasured_items.length})</div>
            {audit.unmeasured_items.length === 0 ? (
              <span className="bc-kpi__meta">None reported by the run.</span>
            ) : (
              <ul style={{ margin: '4px 0 0', paddingLeft: 18, fontSize: 12 }}>
                {audit.unmeasured_items.map((u) => (
                  <li key={u}>{u}</li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <div className="bc-kpi__label">Disclosed failures or limits ({audit.disclosed_failures_or_limits.length})</div>
            {audit.disclosed_failures_or_limits.length === 0 ? (
              <span className="bc-kpi__meta">None reported by the run.</span>
            ) : (
              <ul style={{ margin: '4px 0 0', paddingLeft: 18, fontSize: 12 }}>
                {audit.disclosed_failures_or_limits.map((d) => (
                  <li key={d}>{d}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>

      {/* Exports */}
      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">Paper-Ready Export</div>
            <div className="bc-card__sub">
              Run <span className="bc-mono">{run.run_id}</span> · seed {run.seed} · {run.created_utc}
            </div>
          </div>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">SHA-256 content seal</span>
          <span className="bc-mono" style={{ fontSize: 11, wordBreak: 'break-all' }}>
            {run.content_sha256}
          </span>
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <button
            type="button"
            className="bc-btn bc-btn--primary"
            onClick={() => downloadTextFile(`${stem}.benchmark_run.json`, JSON.stringify(run, null, 2), 'application/json;charset=utf-8')}
          >
            Download Sealed JSON
          </button>
          <button
            type="button"
            className="bc-btn"
            disabled={!run.task1_sqrt4}
            onClick={() => downloadTextFile(`${stem}.task1_metrics.csv`, buildTask1Csv(run), 'text/csv;charset=utf-8')}
          >
            Task 1 Metrics CSV
          </button>
          <button
            type="button"
            className="bc-btn"
            disabled={!run.task1_sqrt4}
            onClick={() => downloadTextFile(`${stem}.task1_traces.csv`, buildTask1TraceCsv(run), 'text/csv;charset=utf-8')}
          >
            Task 1 Trace CSV
          </button>
          <button
            type="button"
            className="bc-btn"
            disabled={!run.task2_hampath}
            onClick={() => downloadTextFile(`${stem}.task2_sweep.csv`, buildTask2Csv(run), 'text/csv;charset=utf-8')}
          >
            Task 2 Sweep CSV
          </button>
        </div>
        <span className="bc-kpi__meta">
          JSON is re-serialized from the loaded run and keeps its content_sha256 field; verify the seal with the backend before citing. CSVs are long-format
          with per-value provenance.
        </span>

        <div className="bc-card__head" style={{ borderBottom: 'none', paddingBottom: 0 }}>
          <div>
            <div className="bc-card__title">LaTeX booktabs table @ {level}</div>
            <div className="bc-card__sub">Same-level only · footnote carries the SHA-256 seal and the in-silico caveat</div>
          </div>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            {copyStatus ? <span className="bc-kpi__meta">{copyStatus}</span> : null}
            <button type="button" className="bc-btn" onClick={() => void copyLatex()}>
              Copy LaTeX
            </button>
            <button
              type="button"
              className="bc-btn"
              onClick={() => downloadTextFile(`${stem}.${level.toLowerCase()}.tex`, latex, 'application/x-tex;charset=utf-8')}
            >
              Download .tex
            </button>
          </div>
        </div>
        <pre
          className="bc-mono"
          style={{
            margin: 0,
            maxHeight: 260,
            overflow: 'auto',
            padding: 10,
            fontSize: 11,
            background: 'var(--sg-group-bg)',
            border: '1px solid var(--sg-hairline-soft)',
            borderRadius: 'var(--sg-radius-sm)',
            whiteSpace: 'pre',
          }}
        >
          {latex}
        </pre>
      </div>
    </div>
  );
}
