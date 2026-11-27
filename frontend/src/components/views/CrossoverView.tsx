/**
 * OWNER: Claude Code (see biocompulate/scratch/claude-brief.md).
 * Task 2 Hamiltonian Path N = 5..20 log-scale Energy & Time crossover curves
 * (Bio DNA vs Silicon Held-Karp DP vs Silicon Brute-Force) with DNA mass-wall shading.
 * All curves are strictly same-level (state.level ↔ state.level).
 */
import { useWorkspace } from '../../state/workspace';
import { fmtEnergy, fmtMassGrams, fmtSci, fmtTime, provenanceClass, provenanceLabel } from '../../lib/format';
import type { CrossoverSummary, HamPathPoint, LevelMetrics, MetricValue, ProvenanceTag } from '../../types/biocompulate';

const EARTH_MASS_G = 5.9722e27;
const BENCH_MASS_G = 1;

const SUP: Record<string, string> = { '-': '⁻', '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹' };
const pow10Label = (e: number): string => `10${String(e).split('').map((c) => SUP[c] ?? c).join('')}`;

/* ───────────────────────── Log line chart ───────────────────────── */

interface SeriesPoint {
  n: number;
  y: number | null;
  /** Point is an extrapolation / capped run → segment drawn dashed. */
  capped: boolean;
}

interface Series {
  key: string;
  label: string;
  color: string;
  points: SeriesPoint[];
}

interface HLine {
  value: number;
  label: string;
  color: string;
}

function LogLineChart({
  series,
  nMin,
  nMax,
  benchWallN,
  earthWallN,
  hlines = [],
  yLabel,
  ariaLabel,
}: {
  series: Series[];
  nMin: number;
  nMax: number;
  benchWallN: number | null;
  earthWallN: number | null;
  hlines?: HLine[];
  yLabel: string;
  ariaLabel: string;
}): React.JSX.Element {
  const W = 560;
  const H = 300;
  const L = 58;
  const R = W - 16;
  const T = 22;
  const B = H - 36;

  const vals = series.flatMap((s) => s.points.map((p) => p.y)).filter((v): v is number => v !== null && Number.isFinite(v) && v > 0);
  hlines.forEach((h) => vals.push(h.value));
  if (vals.length === 0) {
    return (
      <div className="bc-empty">
        <strong>No measurable values</strong>
        <span>Every point in this series is Unmeasured or non-positive in the loaded run.</span>
      </div>
    );
  }
  let lo = Math.floor(Math.log10(Math.min(...vals)));
  let hi = Math.ceil(Math.log10(Math.max(...vals)));
  if (hi === lo) hi = lo + 1;
  const span = hi - lo;
  const step = span > 40 ? 10 : span > 20 ? 5 : span > 10 ? 3 : span > 6 ? 2 : 1;
  lo = Math.floor(lo / step) * step;
  hi = Math.ceil(hi / step) * step;

  const nSpan = Math.max(1, nMax - nMin);
  const xOf = (n: number) => L + ((n - nMin) / nSpan) * (R - L);
  const yOf = (v: number) => B - ((Math.log10(v) - lo) / (hi - lo)) * (B - T);
  const halfStep = (R - L) / nSpan / 2;

  const yTicks: number[] = [];
  for (let e = lo; e <= hi; e += step) yTicks.push(e);
  const nTicks: number[] = [];
  for (let n = nMin; n <= nMax; n += 1) nTicks.push(n);

  const wallX = (n: number | null) => (n === null || n > nMax ? null : Math.max(L, xOf(n) - halfStep));
  const benchX = wallX(benchWallN);
  const earthX = wallX(earthWallN);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={ariaLabel}>
      {/* mass-wall shading */}
      {benchX !== null ? (
        <g>
          <rect x={benchX} y={T} width={R - benchX} height={B - T} fill="var(--landauer-soft)" />
          <line x1={benchX} y1={T} x2={benchX} y2={B} stroke="var(--landauer-color)" strokeDasharray="3 3" />
          <text
            x={benchX > R - 115 ? benchX - 4 : benchX + 4}
            y={B - 6}
            textAnchor={benchX > R - 115 ? 'end' : 'start'}
            fontSize={9}
            fontWeight={600}
            fill="var(--landauer-color)"
          >
            DNA &gt; 1 g (N ≥ {benchWallN})
          </text>
        </g>
      ) : null}
      {earthX !== null ? (
        <g>
          <rect x={earthX} y={T} width={R - earthX} height={B - T} fill="var(--bad-bg)" />
          <line x1={earthX} y1={T} x2={earthX} y2={B} stroke="var(--bad)" strokeDasharray="3 3" />
          <text
            x={earthX > R - 115 ? earthX - 4 : earthX + 4}
            y={B - 18}
            textAnchor={earthX > R - 115 ? 'end' : 'start'}
            fontSize={9}
            fontWeight={600}
            fill="var(--bad)"
          >
            &gt; M⊕ (N ≥ {earthWallN})
          </text>
        </g>
      ) : null}

      {/* grid */}
      {yTicks.map((e) => (
        <g key={e}>
          <line x1={L} y1={yOf(10 ** e)} x2={R} y2={yOf(10 ** e)} stroke="var(--sg-hairline-soft)" />
          <text x={L - 5} y={yOf(10 ** e) + 3} textAnchor="end" fontSize={9} fill="var(--sg-text-secondary)">
            {pow10Label(e)}
          </text>
        </g>
      ))}
      {nTicks.map((n) => (
        <text key={n} x={xOf(n)} y={B + 13} textAnchor="middle" fontSize={9} fill="var(--sg-text-secondary)">
          {n}
        </text>
      ))}
      <line x1={L} y1={B} x2={R} y2={B} stroke="var(--sg-hairline)" />
      <line x1={L} y1={T} x2={L} y2={B} stroke="var(--sg-hairline)" />
      <text x={(L + R) / 2} y={H - 6} textAnchor="middle" fontSize={9.5} fill="var(--sg-text-tertiary)">
        N (graph nodes)
      </text>
      <text x={12} y={(T + B) / 2} textAnchor="middle" fontSize={9.5} fill="var(--sg-text-tertiary)" transform={`rotate(-90 12 ${(T + B) / 2})`}>
        {yLabel} (log₁₀)
      </text>

      {/* reference horizontal lines */}
      {hlines.map((h) => (
        <g key={h.label}>
          <line x1={L} y1={yOf(h.value)} x2={R} y2={yOf(h.value)} stroke={h.color} strokeWidth={1.2} strokeDasharray="6 3" />
          <text x={L + 4} y={yOf(h.value) - 4} fontSize={9} fontWeight={600} fill={h.color}>
            {h.label}
          </text>
        </g>
      ))}

      {/* series: segment-by-segment so capped segments render dashed */}
      {series.map((s) => {
        const pts = s.points.filter((p): p is SeriesPoint & { y: number } => p.y !== null && Number.isFinite(p.y) && p.y > 0);
        return (
          <g key={s.key}>
            {pts.slice(1).map((p, i) => {
              const a = pts[i]!;
              const dashed = a.capped || p.capped;
              return (
                <line
                  key={`${s.key}-${p.n}`}
                  x1={xOf(a.n)}
                  y1={yOf(a.y)}
                  x2={xOf(p.n)}
                  y2={yOf(p.y)}
                  stroke={s.color}
                  strokeWidth={1.8}
                  strokeDasharray={dashed ? '5 3' : undefined}
                />
              );
            })}
            {pts.map((p) => (
              <circle
                key={`${s.key}-pt-${p.n}`}
                cx={xOf(p.n)}
                cy={yOf(p.y)}
                r={2.6}
                fill={p.capped ? '#ffffff' : s.color}
                stroke={s.color}
                strokeWidth={1.2}
              >
                <title>{`${s.label} · N=${p.n} · ${p.y.toExponential(3)}${p.capped ? ' (capped / not completed)' : ''}`}</title>
              </circle>
            ))}
          </g>
        );
      })}

      {/* legend */}
      <g fontSize={9}>
        {series.map((s, i) => (
          <g key={s.key} transform={`translate(${L + 8 + i * 150}, ${T - 10})`}>
            <line x1={0} y1={0} x2={16} y2={0} stroke={s.color} strokeWidth={2} />
            <text x={20} y={3} fill={s.color}>
              {s.label}
            </text>
          </g>
        ))}
      </g>
    </svg>
  );
}

/* ───────────────────────── Helpers ───────────────────────── */

function crossoverText(c: CrossoverSummary | undefined, key: 'crossover_energy_n' | 'crossover_time_n' | 'crossover_edp_n'): string {
  if (!c) return 'Not in run';
  const v = c[key];
  return v === null ? 'None in range' : `N* = ${v}`;
}

function collectProvenance(points: HamPathPoint[], pick: (p: HamPathPoint) => LevelMetrics, metric: (m: LevelMetrics) => MetricValue): ProvenanceTag[] {
  return Array.from(new Set(points.map((p) => metric(pick(p)).provenance)));
}

function ProvenanceBadges({ tags, prefix }: { tags: ProvenanceTag[]; prefix: string }): React.JSX.Element {
  return (
    <>
      {tags.map((t) => (
        <span key={`${prefix}-${t}`} className={provenanceClass(t)}>
          {prefix} {provenanceLabel(t)}
        </span>
      ))}
    </>
  );
}

/* ───────────────────────── View ───────────────────────── */

export function CrossoverView(): React.JSX.Element {
  const { state, runTask2 } = useWorkspace();
  const { run, threshold, level } = state;
  const task2 = run?.task2_hampath ?? null;
  const rawPoints = task2?.by_threshold[threshold] ?? null;

  if (!run || !task2 || !rawPoints || rawPoints.length === 0) {
    return (
      <div className="bc-view">
        <div className="bc-card">
          <div className="bc-empty">
            <strong>No Task 2 sweep for {threshold}</strong>
            <span>
              {!run
                ? 'No sealed benchmark run is loaded. Run Task 2 (N = 5..20) from the toolbar or use “Open Run…” to inspect a sealed JSON report.'
                : !task2
                  ? `Sealed run “${run.run_id}” does not contain Task 2 (Hamiltonian Path).`
                  : `Sealed run “${run.run_id}” has no Task 2 points at threshold ${threshold}.`}
            </span>
            <span className="bc-kpi__meta">Per Synoch honesty rules, no placeholder crossover curves are drawn.</span>
            {state.backendOnline ? (
              <button type="button" className="bc-btn bc-btn--primary" disabled={state.busy !== null} onClick={() => void runTask2()}>
                Run Task 2
              </button>
            ) : null}
          </div>
        </div>
      </div>
    );
  }

  const points = [...rawPoints].sort((a, b) => a.n_nodes - b.n_nodes);
  const nMin = points[0]!.n_nodes;
  const nMax = points[points.length - 1]!.n_nodes;
  const cross = task2.crossovers.filter((c) => c.threshold === threshold && c.level === level);
  const vsBF = cross.find((c) => c.silicon_algorithm === 'brute_force');
  const vsDP = cross.find((c) => c.silicon_algorithm === 'held_karp_dp');
  // Walls are a property of the DNA sweep — fall back to the points themselves if no summary exists.
  const benchWallN = vsBF?.dna_bench_mass_wall_n ?? vsDP?.dna_bench_mass_wall_n ?? points.find((p) => p.bio_exceeds_bench_mass)?.n_nodes ?? null;
  const earthWallN = vsBF?.dna_earth_mass_wall_n ?? vsDP?.dna_earth_mass_wall_n ?? points.find((p) => p.bio_exceeds_earth_mass)?.n_nodes ?? null;
  const anyCapped = points.some((p) => !p.silicon_bf_completed);
  const anyDpIncomplete = points.some((p) => !p.silicon_dp_completed);

  const mkSeries = (metric: (m: LevelMetrics) => MetricValue): Series[] => [
    {
      key: 'bio',
      label: 'Bio DNA (Adleman)',
      color: 'var(--bio-color)',
      points: points.map((p) => ({ n: p.n_nodes, y: metric(p.bio_levels[level]).value, capped: false })),
    },
    {
      key: 'dp',
      label: 'Si Held-Karp DP',
      color: 'var(--si-color)',
      points: points.map((p) => ({ n: p.n_nodes, y: metric(p.silicon_dp_levels[level]).value, capped: !p.silicon_dp_completed })),
    },
    {
      key: 'bf',
      label: 'Si Brute-Force',
      color: 'var(--si-bf-color)',
      points: points.map((p) => ({ n: p.n_nodes, y: metric(p.silicon_bf_levels[level]).value, capped: !p.silicon_bf_completed })),
    },
  ];

  const energySeries = mkSeries((m) => m.energy_to_solution_j);
  const timeSeries = mkSeries((m) => m.time_to_solution_s);
  const massSeries: Series[] = [
    {
      key: 'mass',
      label: 'DNA mass (g)',
      color: 'var(--bio-color)',
      points: points.map((p) => ({ n: p.n_nodes, y: p.bio_dna_mass_g, capped: false })),
    },
  ];

  const provE = {
    bio: collectProvenance(points, (p) => p.bio_levels[level], (m) => m.energy_to_solution_j),
    dp: collectProvenance(points, (p) => p.silicon_dp_levels[level], (m) => m.energy_to_solution_j),
    bf: collectProvenance(points, (p) => p.silicon_bf_levels[level], (m) => m.energy_to_solution_j),
  };
  const provT = {
    bio: collectProvenance(points, (p) => p.bio_levels[level], (m) => m.time_to_solution_s),
    dp: collectProvenance(points, (p) => p.silicon_dp_levels[level], (m) => m.time_to_solution_s),
    bf: collectProvenance(points, (p) => p.silicon_bf_levels[level], (m) => m.time_to_solution_s),
  };

  return (
    <div className="bc-view">
      <div className="bc-banner bc-banner--info">
        <span>
          <strong>
            Task 2 · Hamiltonian Path N = {nMin}..{nMax} @ {threshold} / {level} ({level} ↔ {level} only)
          </strong>
          {anyCapped ? ' · Dashed brute-force segments / hollow points = run capped before completion; values there are not completed measurements.' : ''}
          {anyDpIncomplete ? ' · Some Held-Karp DP points did not complete (dashed).' : ''}
        </span>
      </div>

      <div className="bc-grid-4">
        <div className="bc-kpi">
          <span className="bc-kpi__label">Energy Crossover (DNA beats Si)</span>
          <span className="bc-kpi__val" style={{ fontSize: 13 }}>
            BF {crossoverText(vsBF, 'crossover_energy_n')}
          </span>
          <span className="bc-kpi__val" style={{ fontSize: 13 }}>
            DP {crossoverText(vsDP, 'crossover_energy_n')}
          </span>
          <span className="bc-kpi__meta">Smallest N where Bio energy-to-solution &lt; Silicon</span>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">Time Crossover (DNA faster)</span>
          <span className="bc-kpi__val" style={{ fontSize: 13 }}>
            BF {crossoverText(vsBF, 'crossover_time_n')}
          </span>
          <span className="bc-kpi__val" style={{ fontSize: 13 }}>
            DP {crossoverText(vsDP, 'crossover_time_n')}
          </span>
          <span className="bc-kpi__meta">EDP: BF {crossoverText(vsBF, 'crossover_edp_n')} · DP {crossoverText(vsDP, 'crossover_edp_n')}</span>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">1 g Benchtop DNA Mass Wall</span>
          <span className="bc-kpi__val" style={{ color: benchWallN !== null ? 'var(--warn)' : undefined }}>
            {benchWallN !== null ? `N = ${benchWallN}` : 'Not reached'}
          </span>
          <span className="bc-kpi__meta">First N whose modeled ssDNA mass exceeds 1 g</span>
        </div>
        <div className="bc-kpi">
          <span className="bc-kpi__label">Earth Mass Wall (M⊕)</span>
          <span className="bc-kpi__val" style={{ color: earthWallN !== null ? 'var(--bad)' : undefined }}>
            {earthWallN !== null ? `N = ${earthWallN}` : 'Not reached'}
          </span>
          <span className="bc-kpi__meta">Max modeled mass at N={nMax}: {fmtMassGrams(points[points.length - 1]!.bio_dna_mass_g)}</span>
        </div>
      </div>

      <div className="bc-grid-2">
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Energy to Solution (J) @ {level}</div>
              <div className="bc-card__sub">Shaded: DNA mass walls (amber &gt; 1 g, red &gt; M⊕)</div>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
            <ProvenanceBadges tags={provE.bio} prefix="Bio" />
            <ProvenanceBadges tags={provE.dp} prefix="DP" />
            <ProvenanceBadges tags={provE.bf} prefix="BF" />
          </div>
          <div className="bc-chart-box">
            <LogLineChart
              series={energySeries}
              nMin={nMin}
              nMax={nMax}
              benchWallN={benchWallN}
              earthWallN={earthWallN}
              yLabel="Energy (J)"
              ariaLabel={`Energy to solution vs N at ${threshold} ${level}`}
            />
          </div>
        </div>
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Time to Solution (s) @ {level}</div>
              <div className="bc-card__sub">Same series and mass-wall shading</div>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
            <ProvenanceBadges tags={provT.bio} prefix="Bio" />
            <ProvenanceBadges tags={provT.dp} prefix="DP" />
            <ProvenanceBadges tags={provT.bf} prefix="BF" />
          </div>
          <div className="bc-chart-box">
            <LogLineChart
              series={timeSeries}
              nMin={nMin}
              nMax={nMax}
              benchWallN={benchWallN}
              earthWallN={earthWallN}
              yLabel="Time (s)"
              ariaLabel={`Time to solution vs N at ${threshold} ${level}`}
            />
          </div>
        </div>
      </div>

      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">DNA Physical Mass (g) vs N</div>
            <div className="bc-card__sub">Modeled ssDNA mass needed to encode all candidate paths (level-independent)</div>
          </div>
          <span className={provenanceClass('analytical')}>{provenanceLabel('analytical')} · Avogadro × nt mass</span>
        </div>
        <div className="bc-chart-box">
          <LogLineChart
            series={massSeries}
            nMin={nMin}
            nMax={nMax}
            benchWallN={benchWallN}
            earthWallN={earthWallN}
            hlines={[
              { value: BENCH_MASS_G, label: '1 g benchtop', color: 'var(--landauer-color)' },
              { value: EARTH_MASS_G, label: 'M⊕ = 5.97×10²⁷ g', color: 'var(--bad)' },
            ]}
            yLabel="Mass (g)"
            ariaLabel="DNA mass vs N"
          />
        </div>
      </div>

      {cross.length > 0 ? (
        <div className="bc-card">
          <div className="bc-card__head">
            <div className="bc-card__title">Backend Crossover Interpretation @ {threshold} / {level}</div>
          </div>
          {cross.map((c) => (
            <span key={c.silicon_algorithm} className="bc-kpi__meta">
              <span className={c.silicon_algorithm === 'brute_force' ? 'bc-pill bc-pill--bf' : 'bc-pill bc-pill--si'}>
                {c.silicon_algorithm}
              </span>{' '}
              {c.interpretation}
            </span>
          ))}
        </div>
      ) : (
        <div className="bc-banner bc-banner--warn">
          <span>No crossover summaries for {threshold} / {level} are present in this run; the KPIs above read “Not in run”.</span>
        </div>
      )}

      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">N = {nMin}..{nMax} Data Table @ {threshold} / {level}</div>
            <div className="bc-card__sub">“Capped” = brute-force search stopped before completion; its value is not a completed run</div>
          </div>
        </div>
        <div className="bc-table-wrap">
          <table className="bc-table">
            <thead>
              <tr>
                <th className="num">N</th>
                <th className="num">Edges</th>
                <th className="num">Candidate paths</th>
                <th className="num">DNA mass</th>
                <th>Mass</th>
                <th className="num">Bio E</th>
                <th className="num">DP E</th>
                <th className="num">BF E</th>
                <th className="num">Bio t</th>
                <th className="num">DP t</th>
                <th className="num">BF t</th>
                <th>BF status</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.n_nodes}>
                  <td className="num">{p.n_nodes}</td>
                  <td className="num">{p.edge_count}</td>
                  <td className="num">{fmtSci(p.bio_candidate_paths)}</td>
                  <td className="num">{fmtMassGrams(p.bio_dna_mass_g)}</td>
                  <td>
                    {p.bio_exceeds_earth_mass ? (
                      <span className="bc-pill bc-pill--bad">&gt;M⊕</span>
                    ) : p.bio_exceeds_bench_mass ? (
                      <span className="bc-pill bc-pill--warn">&gt;1 g</span>
                    ) : (
                      <span className="bc-pill bc-pill--ok">≤1 g</span>
                    )}
                  </td>
                  <td className="num">{fmtEnergy(p.bio_levels[level].energy_to_solution_j.value)}</td>
                  <td className="num">{fmtEnergy(p.silicon_dp_levels[level].energy_to_solution_j.value)}</td>
                  <td className="num">{fmtEnergy(p.silicon_bf_levels[level].energy_to_solution_j.value)}</td>
                  <td className="num">{fmtTime(p.bio_levels[level].time_to_solution_s.value)}</td>
                  <td className="num">{fmtTime(p.silicon_dp_levels[level].time_to_solution_s.value)}</td>
                  <td className="num">{fmtTime(p.silicon_bf_levels[level].time_to_solution_s.value)}</td>
                  <td>
                    {p.silicon_bf_completed ? (
                      <span className="bc-pill bc-pill--ok">Completed</span>
                    ) : (
                      <span className="bc-pill bc-pill--warn" title={p.silicon_bf_cap_reason ?? 'No cap reason recorded'}>
                        Capped
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
