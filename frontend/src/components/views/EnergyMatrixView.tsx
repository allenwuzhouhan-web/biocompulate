/**
 * OWNER: Claude Code (see biocompulate/scratch/claude-brief.md).
 * Task 1 T1–T3 comparison at ONE system level (state.level ↔ state.level, never mixed),
 * pure-SVG log-scale Energy/op chart with the run's Landauer floor, plus EDP & Error Rate charts.
 */
import { useWorkspace } from '../../state/workspace';
import { fmtEnergy, fmtPercent, fmtSci, fmtTime, provenanceClass, provenanceLabel } from '../../lib/format';
import type { LevelComparison, LevelMetrics, MetricValue, SystemLevel, ThresholdId } from '../../types/biocompulate';

const THRESHOLDS: ThresholdId[] = ['T1', 'T2', 'T3'];

const LEVEL_INFO: Record<SystemLevel, string> = {
  L1: 'L1 Core — strand-displacement steps vs. CMOS gate switching only',
  L2: 'L2 Device — adds thermal block / optical reader vs. SoC package overhead',
  L3: 'L3 Lifecycle — adds oligo synthesis vs. amortized wafer fabrication',
};

/* ───────────────────────── Scale helpers ───────────────────────── */

const SUP: Record<string, string> = { '-': '⁻', '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹' };
const pow10Label = (e: number): string => `10${String(e).split('').map((c) => SUP[c] ?? c).join('')}`;

interface Scale {
  kind: 'log' | 'linear';
  min: number;
  max: number;
  ticks: { v: number; label: string }[];
  map: (v: number, x0: number, x1: number) => number;
}

function buildScale(values: number[], forceLog: boolean, unitSuffix = ''): Scale | null {
  const finite = values.filter((v) => Number.isFinite(v));
  if (finite.length === 0) return null;
  const allPositive = finite.every((v) => v > 0);
  if (forceLog || allPositive) {
    const pos = finite.filter((v) => v > 0);
    if (pos.length === 0) return null;
    // one padding decade below the minimum so the smallest bar stays visible
    let lo = Math.floor(Math.log10(Math.min(...pos))) - 1;
    let hi = Math.ceil(Math.log10(Math.max(...pos)));
    if (hi === lo) hi = lo + 1;
    const span = hi - lo;
    const step = span > 12 ? 3 : span > 6 ? 2 : 1;
    lo = Math.floor(lo / step) * step;
    hi = Math.ceil(hi / step) * step;
    const ticks: Scale['ticks'] = [];
    for (let e = lo; e <= hi; e += step) ticks.push({ v: 10 ** e, label: pow10Label(e) });
    return {
      kind: 'log',
      min: 10 ** lo,
      max: 10 ** hi,
      ticks,
      map: (v, x0, x1) => x0 + ((Math.log10(Math.max(v, 10 ** lo)) - lo) / (hi - lo)) * (x1 - x0),
    };
  }
  const maxV = Math.max(...finite, 0);
  let niceMax = 1;
  if (maxV > 0) {
    const mag = 10 ** Math.floor(Math.log10(maxV));
    niceMax = ([1, 2, 5, 10].find((m) => m * mag >= maxV) ?? 10) * mag;
  }
  const ticks: Scale['ticks'] = [];
  for (let i = 0; i <= 4; i += 1) {
    const v = (niceMax * i) / 4;
    ticks.push({ v, label: `${Number(v.toPrecision(3))}${unitSuffix}` });
  }
  return { kind: 'linear', min: 0, max: niceMax, ticks, map: (v, x0, x1) => x0 + (v / niceMax) * (x1 - x0) };
}

/* ───────────────────────── Horizontal bar chart ───────────────────────── */

interface BarRow {
  key: string;
  group: ThresholdId;
  label: string;
  value: number | null;
  color: string;
  provenance: MetricValue['provenance'] | null;
  display: string;
}

interface RefLine {
  value: number;
  label: string;
  color: string;
}

function HBarChart({
  rows,
  activeGroup,
  scaleOverride,
  refLine,
  ariaLabel,
}: {
  rows: BarRow[];
  activeGroup: ThresholdId;
  scaleOverride?: Scale | null;
  refLine?: RefLine | null;
  ariaLabel: string;
}): React.JSX.Element {
  const W = 560;
  const rowH = 22;
  const groupGap = 10;
  const top = 26;
  const left = 96;
  const right = W - 92;
  const groups = THRESHOLDS.filter((t) => rows.some((r) => r.group === t));
  const scale = scaleOverride ?? null;
  let y = top;
  const placed: (BarRow & { y: number })[] = [];
  groups.forEach((g, gi) => {
    if (gi > 0) y += groupGap;
    rows.filter((r) => r.group === g).forEach((r) => {
      placed.push({ ...r, y });
      y += rowH;
    });
  });
  const H = y + 26;

  if (!scale) {
    return (
      <div className="bc-empty">
        <strong>No measurable values</strong>
        <span>All values for this metric are Unmeasured in the loaded run.</span>
      </div>
    );
  }

  const xOf = (v: number) => scale.map(v, left, right);
  const refX = refLine && refLine.value >= scale.min && refLine.value <= scale.max ? xOf(refLine.value) : null;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={ariaLabel}>
      {/* active group band */}
      {groups.map((g) => {
        const gRows = placed.filter((p) => p.group === g);
        if (gRows.length === 0 || g !== activeGroup) return null;
        const y0 = gRows[0]!.y - 3;
        const y1 = gRows[gRows.length - 1]!.y + rowH - 1;
        return <rect key={g} x={4} y={y0} width={W - 8} height={y1 - y0} rx={4} fill="var(--sg-selection)" opacity={0.35} />;
      })}

      {/* grid + ticks */}
      {scale.ticks.map((t) => {
        const tx = xOf(t.v);
        return (
          <g key={t.label}>
            <line x1={tx} y1={top - 6} x2={tx} y2={H - 22} stroke="var(--sg-hairline-soft)" />
            <text x={tx} y={H - 8} textAnchor="middle" fontSize={9} fill="var(--sg-text-secondary)">
              {t.label}
            </text>
          </g>
        );
      })}
      <line x1={left} y1={top - 6} x2={left} y2={H - 22} stroke="var(--sg-hairline)" />

      {/* group labels */}
      {groups.map((g) => {
        const gRows = placed.filter((p) => p.group === g);
        const mid = (gRows[0]!.y + gRows[gRows.length - 1]!.y + rowH) / 2;
        return (
          <text key={g} x={10} y={mid + 4} fontSize={11} fontWeight={700} fill={g === activeGroup ? 'var(--sg-text-strong)' : 'var(--sg-text-secondary)'}>
            {g}
          </text>
        );
      })}

      {/* bars */}
      {placed.map((p) => {
        const barY = p.y + 3;
        const barH = rowH - 8;
        return (
          <g key={p.key}>
            <text x={left - 6} y={barY + barH - 3} textAnchor="end" fontSize={9.5} fill={p.color}>
              {p.label}
            </text>
            {p.value === null || !Number.isFinite(p.value) ? (
              <text x={left + 6} y={barY + barH - 3} fontSize={9.5} fill="var(--bad)" fontStyle="italic">
                Unmeasured
              </text>
            ) : (
              <>
                <rect x={left} y={barY} width={Math.max(1.5, xOf(p.value) - left)} height={barH} rx={2} fill={p.color} opacity={0.85} />
                <text x={Math.max(1.5, xOf(p.value)) + 5} y={barY + barH - 3} fontSize={9} fill="var(--sg-text)" fontFamily="var(--sg-font-mono)">
                  {p.display}
                </text>
              </>
            )}
          </g>
        );
      })}

      {/* reference line (Landauer) */}
      {refLine && refX !== null ? (
        <g>
          <line x1={refX} y1={top - 14} x2={refX} y2={H - 22} stroke={refLine.color} strokeWidth={1.5} strokeDasharray="5 3" />
          <text x={refX + 4} y={top - 10} fontSize={9} fontWeight={600} fill={refLine.color}>
            {refLine.label}
          </text>
        </g>
      ) : null}
      <text x={right} y={14} textAnchor="end" fontSize={9} fill="var(--sg-text-tertiary)">
        {scale.kind === 'log' ? 'log₁₀ scale' : 'linear scale'}
      </text>
    </svg>
  );
}

/* ───────────────────────── Data plumbing ───────────────────────── */

interface Slice {
  t: ThresholdId;
  bio: LevelMetrics;
  si: LevelMetrics;
  cmp: LevelComparison | null;
}

function winnerPill(w: LevelComparison['energy_winner'] | undefined): React.JSX.Element {
  switch (w) {
    case 'bio_dna':
      return <span className="bc-pill bc-pill--bio">bio_dna</span>;
    case 'silicon_cmos':
      return <span className="bc-pill bc-pill--si">silicon_cmos</span>;
    case 'tie':
      return <span className="bc-pill">tie</span>;
    default:
      return <span className="bc-pill bc-pill--warn">indeterminate</span>;
  }
}

function metricRows(
  slices: Slice[],
  pick: (m: LevelMetrics) => MetricValue,
  fmt: (v: number | null) => string,
): BarRow[] {
  return slices.flatMap((s) => [
    {
      key: `${s.t}-bio`,
      group: s.t,
      label: 'Bio DNA',
      value: pick(s.bio).value,
      color: 'var(--bio-color)',
      provenance: pick(s.bio).provenance,
      display: fmt(pick(s.bio).value),
    },
    {
      key: `${s.t}-si`,
      group: s.t,
      label: 'Silicon CMOS',
      value: pick(s.si).value,
      color: 'var(--si-color)',
      provenance: pick(s.si).provenance,
      display: fmt(pick(s.si).value),
    },
  ]);
}

function ProvenanceStrip({ rows }: { rows: BarRow[] }): React.JSX.Element {
  const tags = Array.from(new Set(rows.map((r) => r.provenance).filter((p): p is MetricValue['provenance'] => p !== null)));
  return (
    <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
      {tags.map((t) => (
        <span key={t} className={provenanceClass(t)}>
          {provenanceLabel(t)}
        </span>
      ))}
    </div>
  );
}

/* ───────────────────────── View ───────────────────────── */

export function EnergyMatrixView(): React.JSX.Element {
  const { state } = useWorkspace();
  const { run, level, threshold } = state;
  const task1 = run?.task1_sqrt4 ?? null;

  if (!run || !task1) {
    return (
      <div className="bc-view">
        <div className="bc-card">
          <div className="bc-empty">
            <strong>No Task 1 energy data loaded</strong>
            <span>
              {!run
                ? 'Run Task 1 or the full suite from the toolbar, or use “Open Run…” to inspect a sealed JSON report.'
                : `Sealed run “${run.run_id}” does not contain Task 1, so there is no T1–T3 energy matrix to show.`}
            </span>
            <span className="bc-kpi__meta">Per Synoch honesty rules, no placeholder energies are shown.</span>
          </div>
        </div>
      </div>
    );
  }

  const slices: Slice[] = THRESHOLDS.flatMap((t) => {
    const r = task1.by_threshold[t];
    if (!r) return [];
    return [{ t, bio: r.bio_levels[level], si: r.silicon_levels[level], cmp: r.comparisons[level] ?? null }];
  });
  const missing = THRESHOLDS.filter((t) => !task1.by_threshold[t]);
  const landauer = run.constants.landauer_j_per_bit_300k;

  const energyRows = metricRows(slices, (m) => m.energy_per_op_j, fmtEnergy);
  const edpRows = metricRows(slices, (m) => m.energy_delay_product_js, (v) => (v === null ? 'Unmeasured' : `${fmtSci(v)} J·s`));
  const errRows = metricRows(slices, (m) => m.error_rate, fmtPercent);

  const energyVals = energyRows.map((r) => r.value).filter((v): v is number => v !== null);
  const energyScale = energyVals.length ? buildScale([...energyVals, landauer], true) : null;
  const edpScale = buildScale(edpRows.map((r) => r.value).filter((v): v is number => v !== null), true);
  const errVals = errRows.map((r) => r.value).filter((v): v is number => v !== null).map((v) => v * 100);
  const errScale = buildScale(errVals, false, '%');
  const errRowsPct: BarRow[] = errRows.map((r) => ({ ...r, value: r.value === null ? null : r.value * 100 }));

  return (
    <div className="bc-view">
      <div className="bc-banner bc-banner--info">
        <span>
          <strong>
            Strictly Same-Level Comparison ({level} ↔ {level})
          </strong>{' '}
          · {LEVEL_INFO[level]}. Bio and silicon values from different levels are never placed on the same ratio. Switch L1/L2/L3 in the toolbar to
          re-slice the whole matrix.
          {!run.honesty_audit.non_mixing_levels_enforced ? ' ⚠ This run reports non-mixing enforcement as FALSE.' : ''}
        </span>
      </div>
      {missing.length > 0 ? (
        <div className="bc-banner bc-banner--warn">
          <span>
            Thresholds {missing.join(', ')} are absent from run “{run.run_id}” and are omitted (not estimated).
          </span>
        </div>
      ) : null}

      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">Energy / op (J/op) · T1–T3 @ {level}</div>
            <div className="bc-card__sub">
              Dashed line = Landauer limit kT·ln2 at 300 K = {landauer.toExponential(2)} J/bit (from run constants)
            </div>
          </div>
          <ProvenanceStrip rows={energyRows} />
        </div>
        <div className="bc-chart-box">
          <HBarChart
            rows={energyRows}
            activeGroup={threshold}
            scaleOverride={energyScale}
            refLine={{ value: landauer, label: `Landauer ${landauer.toExponential(2)} J`, color: 'var(--landauer-color)' }}
            ariaLabel={`Energy per operation at ${level}, log scale, with Landauer limit`}
          />
        </div>
      </div>

      <div className="bc-grid-2">
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Energy-Delay Product (J·s) @ {level}</div>
              <div className="bc-card__sub">Lower is better · log₁₀ scale</div>
            </div>
            <ProvenanceStrip rows={edpRows} />
          </div>
          <div className="bc-chart-box">
            <HBarChart rows={edpRows} activeGroup={threshold} scaleOverride={edpScale} ariaLabel={`Energy-delay product at ${level}`} />
          </div>
        </div>
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Error Rate (%) @ {level}</div>
              <div className="bc-card__sub">
                {errScale?.kind === 'log' ? 'log₁₀ scale' : 'Linear scale — a 0% error rate cannot be placed on a log axis'}
              </div>
            </div>
            <ProvenanceStrip rows={errRows} />
          </div>
          <div className="bc-chart-box">
            <HBarChart rows={errRowsPct} activeGroup={threshold} scaleOverride={errScale} ariaLabel={`Error rate at ${level}`} />
          </div>
        </div>
      </div>

      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">T1–T3 Comparison Table @ {level}</div>
            <div className="bc-card__sub">× Landauer = energy/op ÷ {landauer.toExponential(2)} J · winner pills from the run's same-level comparison</div>
          </div>
        </div>
        <div className="bc-table-wrap">
          <table className="bc-table">
            <thead>
              <tr>
                <th>Thr.</th>
                <th>Substrate</th>
                <th className="num">Energy / op</th>
                <th className="num">Time</th>
                <th className="num">Energy to Solution</th>
                <th className="num">Error Rate</th>
                <th className="num">EDP (J·s)</th>
                <th className="num">× Landauer</th>
                <th>Provenance</th>
                <th className="num">Bio/Si energy</th>
                <th>Energy winner</th>
                <th>EDP winner</th>
              </tr>
            </thead>
            <tbody>
              {slices.flatMap((s) =>
                [
                  { name: 'Bio DNA', pill: 'bc-pill bc-pill--bio', m: s.bio },
                  { name: 'Silicon CMOS', pill: 'bc-pill bc-pill--si', m: s.si },
                ].map(({ name, pill, m }, i) => (
                  <tr key={`${s.t}-${name}`} style={s.t === threshold ? { background: 'rgba(173, 214, 255, 0.25)' } : undefined}>
                    {i === 0 ? (
                      <td rowSpan={2}>
                        <strong>{s.t}</strong>
                      </td>
                    ) : null}
                    <td>
                      <span className={pill}>{name}</span>
                    </td>
                    <td className="num">{fmtEnergy(m.energy_per_op_j.value)}</td>
                    <td className="num">{fmtTime(m.time_to_solution_s.value)}</td>
                    <td className="num">{fmtEnergy(m.energy_to_solution_j.value)}</td>
                    <td className="num">{fmtPercent(m.error_rate.value)}</td>
                    <td className="num">{m.energy_delay_product_js.value === null ? 'Unmeasured' : fmtSci(m.energy_delay_product_js.value)}</td>
                    <td className="num">{m.landauer_ratio === null ? 'Unmeasured' : `${fmtSci(m.landauer_ratio)}×`}</td>
                    <td>
                      <span className={provenanceClass(m.energy_per_op_j.provenance)} title={m.energy_per_op_j.formula_or_source}>
                        {provenanceLabel(m.energy_per_op_j.provenance)}
                      </span>
                    </td>
                    {i === 0 ? (
                      <>
                        <td rowSpan={2} className="num">
                          {s.cmp?.energy_ratio_bio_over_silicon == null ? 'Unmeasured' : `${fmtSci(s.cmp.energy_ratio_bio_over_silicon)}×`}
                        </td>
                        <td rowSpan={2}>{winnerPill(s.cmp?.energy_winner)}</td>
                        <td rowSpan={2}>{winnerPill(s.cmp?.edp_winner)}</td>
                      </>
                    ) : null}
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
        {slices.some((s) => s.cmp?.summary) ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            {slices.map((s) =>
              s.cmp?.summary ? (
                <span key={s.t} className="bc-kpi__meta">
                  <strong>{s.t}:</strong> {s.cmp.summary}
                </span>
              ) : null,
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
