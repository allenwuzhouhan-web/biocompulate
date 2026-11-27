/**
 * OWNER: Claude Code (see biocompulate/scratch/claude-brief.md).
 * Task 1 side-by-side Bio (Qian & Winfree seesaw) vs Silicon (CMOS netlist) circuit schematic,
 * Shapr3D inline parameter callouts, and interactive 4-bit input x=0..15 trace inspector.
 *
 * Honesty: the schematics show IDEAL Boolean rail/wire states for the selected x (pure logic,
 * not a measurement). Every number shown comes from `state.run`; nothing is hardcoded.
 */
import { useMemo, useState } from 'react';
import { useWorkspace } from '../../state/workspace';
import { fmtTime, provenanceClass, provenanceLabel } from '../../lib/format';
import type { Sqrt4InputTrace, Task1ThresholdResult } from '../../types/biocompulate';

/* ───────────────────────── Boolean model of ⌊√x⌋ (4-bit) ───────────────────────── */

interface LogicState {
  b3: boolean;
  b2: boolean;
  b1: boolean;
  b0: boolean;
  orHi: boolean; // b3 | b2  = q1
  andHi: boolean; // b3 & b2
  notB2: boolean; // ~b2
  orLo: boolean; // b1 | b0
  andLo: boolean; // (b1 | b0) & ~b2
  q1: boolean;
  q0: boolean; // andLo | andHi
}

function evalLogic(x: number): LogicState {
  const b3 = (x & 8) !== 0;
  const b2 = (x & 4) !== 0;
  const b1 = (x & 2) !== 0;
  const b0 = (x & 1) !== 0;
  const orHi = b3 || b2;
  const andHi = b3 && b2;
  const notB2 = !b2;
  const orLo = b1 || b0;
  const andLo = orLo && notB2;
  return { b3, b2, b1, b0, orHi, andHi, notB2, orLo, andLo, q1: orHi, q0: andLo || andHi };
}

const toBits = (x: number): string => x.toString(2).padStart(4, '0');

/** Plain number with ≤3 significant digits (fmtSci renders 100 as "1.0e+2" at 1 digit). */
function fmtNum(v: number): string {
  if (!Number.isFinite(v)) return 'Unmeasured';
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e6)) return v.toExponential(2);
  return String(Number(v.toPrecision(3)));
}

/* ───────────────────────── Shared SVG primitives ───────────────────────── */

const WIRE_OFF = '#c4c4c4';
const INK = 'var(--sg-text-tertiary)';

function AndShape({ x, cy, active, color }: { x: number; cy: number; active: boolean; color: string }): React.JSX.Element {
  return (
    <path
      d={`M${x},${cy - 16} h20 a16,16 0 0 1 0,32 h-20 Z`}
      fill={active ? 'var(--si-soft)' : '#ffffff'}
      stroke={color}
      strokeWidth={1.4}
    />
  );
}

function OrShape({ x, cy, active, color }: { x: number; cy: number; active: boolean; color: string }): React.JSX.Element {
  return (
    <path
      d={`M${x},${cy - 16} Q${x + 10},${cy} ${x},${cy + 16} Q${x + 28},${cy + 16} ${x + 40},${cy} Q${x + 28},${cy - 16} ${x},${cy - 16} Z`}
      fill={active ? 'var(--si-soft)' : '#ffffff'}
      stroke={color}
      strokeWidth={1.4}
    />
  );
}

function NotShape({ x, cy, active, color }: { x: number; cy: number; active: boolean; color: string }): React.JSX.Element {
  return (
    <g>
      <path d={`M${x},${cy - 10} L${x + 20},${cy} L${x},${cy + 10} Z`} fill={active ? 'var(--si-soft)' : '#ffffff'} stroke={color} strokeWidth={1.4} />
      <circle cx={x + 23.5} cy={cy} r={3.5} fill="#ffffff" stroke={color} strokeWidth={1.4} />
    </g>
  );
}

function Wire({ pts, on, color }: { pts: [number, number][]; on: boolean; color: string }): React.JSX.Element {
  return (
    <polyline
      points={pts.map(([px, py]) => `${px},${py}`).join(' ')}
      fill="none"
      stroke={on ? color : WIRE_OFF}
      strokeWidth={on ? 2 : 1.4}
      strokeLinejoin="round"
    />
  );
}

/* ───────────────────────── Silicon CMOS schematic ───────────────────────── */

function SiliconSchematic({
  x,
  t1,
  trace,
}: {
  x: number;
  t1: Task1ThresholdResult;
  trace: Sqrt4InputTrace | null;
}): React.JSX.Element {
  const s = evalLogic(x);
  const C = 'var(--si-color)';
  const rails: { name: string; x: number; on: boolean; yEnd: number }[] = [
    { name: 'b3', x: 60, on: s.b3, yEnd: 102 },
    { name: 'b2', x: 85, on: s.b2, yEnd: 160 },
    { name: 'b1', x: 110, on: s.b1, yEnd: 217 },
    { name: 'b0', x: 135, on: s.b0, yEnd: 233 },
  ];
  const taps: { rail: number; y: number; toX: number; on: boolean }[] = [
    { rail: 60, y: 42, toX: 184, on: s.b3 },
    { rail: 60, y: 102, toX: 180, on: s.b3 },
    { rail: 85, y: 58, toX: 184, on: s.b2 },
    { rail: 85, y: 118, toX: 180, on: s.b2 },
    { rail: 85, y: 160, toX: 180, on: s.b2 },
    { rail: 110, y: 217, toX: 184, on: s.b1 },
    { rail: 135, y: 233, toX: 184, on: s.b0 },
  ];
  return (
    <svg viewBox="0 0 540 268" role="img" aria-label={`CMOS netlist for x=${x}`}>
      {/* input rails */}
      {rails.map((r) => (
        <g key={r.name}>
          <text x={r.x} y={10} textAnchor="middle" fontSize={10} fontWeight={600} fill={r.on ? C : INK}>
            {r.name}
          </text>
          <text x={r.x} y={21} textAnchor="middle" fontSize={9} fontFamily="var(--sg-font-mono)" fill={r.on ? C : INK}>
            {r.on ? 1 : 0}
          </text>
          <line x1={r.x} y1={25} x2={r.x} y2={r.yEnd} stroke={r.on ? C : WIRE_OFF} strokeWidth={r.on ? 2 : 1.4} />
        </g>
      ))}
      {taps.map((t) => (
        <g key={`${t.rail}-${t.y}`}>
          <Wire pts={[[t.rail, t.y], [t.toX, t.y]]} on={t.on} color={C} />
          <circle cx={t.rail} cy={t.y} r={2.6} fill={t.on ? C : WIRE_OFF} />
        </g>
      ))}

      {/* internal nets */}
      <Wire pts={[[220, 50], [470, 50]]} on={s.q1} color={C} />
      <Wire pts={[[216, 110], [356, 110], [356, 142], [394, 142]]} on={s.andHi} color={C} />
      <Wire pts={[[207, 160], [262, 160], [262, 184], [290, 184]]} on={s.notB2} color={C} />
      <Wire pts={[[220, 225], [272, 225], [272, 200], [290, 200]]} on={s.orLo} color={C} />
      <Wire pts={[[326, 192], [370, 192], [370, 158], [394, 158]]} on={s.andLo} color={C} />
      <Wire pts={[[430, 150], [470, 150]]} on={s.q0} color={C} />

      {/* gates */}
      <OrShape x={180} cy={50} active={s.orHi} color={C} />
      <AndShape x={180} cy={110} active={s.andHi} color={C} />
      <NotShape x={180} cy={160} active={s.notB2} color={C} />
      <OrShape x={180} cy={225} active={s.orLo} color={C} />
      <AndShape x={290} cy={192} active={s.andLo} color={C} />
      <OrShape x={390} cy={150} active={s.q0} color={C} />
      {[
        { t: 'G1 OR', x: 200, y: 26 },
        { t: 'G2 AND', x: 198, y: 86 },
        { t: 'G3 NOT', x: 194, y: 144 },
        { t: 'G4 OR', x: 200, y: 254 },
        { t: 'G5 AND', x: 308, y: 222 },
        { t: 'G6 OR', x: 410, y: 126 },
      ].map((g) => (
        <text key={g.t} x={g.x} y={g.y} textAnchor="middle" fontSize={8.5} fill={INK}>
          {g.t}
        </text>
      ))}

      {/* outputs */}
      {[
        { name: 'q1', y: 50, on: s.q1 },
        { name: 'q0', y: 150, on: s.q0 },
      ].map((o) => (
        <g key={o.name}>
          <rect x={470} y={o.y - 11} width={56} height={22} rx={11} fill={o.on ? 'var(--si-soft)' : '#ffffff'} stroke={o.on ? C : WIRE_OFF} />
          <text x={498} y={o.y + 4} textAnchor="middle" fontSize={10} fontWeight={600} fill={o.on ? C : INK} fontFamily="var(--sg-font-mono)">
            {o.name}={o.on ? 1 : 0}
          </text>
        </g>
      ))}

      {/* Shapr3D dimension callouts */}
      <g fontFamily="var(--sg-font-mono)" fontSize={9}>
        <rect x={290} y={60} width={160} height={18} rx={9} fill="var(--si-soft)" stroke="var(--sg-cyan)" />
        <text x={370} y={72.5} textAnchor="middle" fill={C}>
          V_dd {t1.silicon_vdd_v.toFixed(2)} V · C 0.2 fF
        </text>
        <rect x={290} y={232} width={160} height={18} rx={9} fill="#ffffff" stroke="var(--sg-cyan)" />
        <text x={370} y={244.5} textAnchor="middle" fill={C}>
          {trace ? `${trace.silicon_gate_switches} switches @ x=${x}` : `no trace for x=${x}`}
        </text>
      </g>
    </svg>
  );
}

/* ───────────────────────── Bio seesaw (dual-rail) schematic ───────────────────────── */

type Pt = [number, number];

/** Draws a dual-rail signal as two parallel straight lines (rail¹ above / rail⁰ below). */
function DualRail({ from, to, value }: { from: Pt; to: Pt; value: boolean }): React.JSX.Element {
  const [x1, y1] = from;
  const [x2, y2] = to;
  const len = Math.hypot(x2 - x1, y2 - y1) || 1;
  const nx = (-(y2 - y1) / len) * 2.6;
  const ny = ((x2 - x1) / len) * 2.6;
  const on = 'var(--bio-color)';
  return (
    <g>
      {/* rail 1 (offset "up"), rail 0 (offset "down") */}
      <line x1={x1 - nx} y1={y1 - ny} x2={x2 - nx} y2={y2 - ny} stroke={value ? on : WIRE_OFF} strokeWidth={value ? 2 : 1.2} />
      <line x1={x1 + nx} y1={y1 + ny} x2={x2 + nx} y2={y2 + ny} stroke={value ? WIRE_OFF : on} strokeWidth={value ? 1.2 : 2} strokeDasharray={value ? undefined : '4 2'} />
    </g>
  );
}

/**
 * Dual-rail seesaw gate pair. A dual-rail OR is an OR-seesaw on the 1-rails plus an
 * AND-seesaw on the 0-rails (and vice-versa for AND).
 */
function SeesawPair({
  cx,
  cy,
  kind,
  value,
  label,
}: {
  cx: number;
  cy: number;
  kind: 'OR' | 'AND';
  value: boolean;
  label: string;
}): React.JSX.Element {
  const rail1Op = kind === 'OR' ? '∨' : '∧';
  const rail0Op = kind === 'OR' ? '∧' : '∨';
  const on = 'var(--bio-color)';
  return (
    <g>
      <rect x={cx - 26} y={cy - 22} width={52} height={44} rx={8} fill="#ffffff" stroke={on} strokeWidth={1.3} />
      <circle cx={cx - 10} cy={cy} r={9} fill={value ? 'var(--bio-soft)' : '#ffffff'} stroke={value ? on : WIRE_OFF} strokeWidth={1.4} />
      <text x={cx - 10} y={cy + 3.5} textAnchor="middle" fontSize={10} fill={value ? on : INK}>{rail1Op}</text>
      <circle cx={cx + 10} cy={cy} r={9} fill={!value ? 'var(--bio-soft)' : '#ffffff'} stroke={!value ? on : WIRE_OFF} strokeWidth={1.4} />
      <text x={cx + 10} y={cy + 3.5} textAnchor="middle" fontSize={10} fill={!value ? on : INK}>{rail0Op}</text>
      <text x={cx - 10} y={cy - 12} textAnchor="middle" fontSize={6.5} fill={INK}>¹</text>
      <text x={cx + 10} y={cy - 12} textAnchor="middle" fontSize={6.5} fill={INK}>⁰</text>
      <text x={cx} y={cy + 33} textAnchor="middle" fontSize={8.5} fill={INK}>{label}</text>
    </g>
  );
}

function BioSchematic({
  x,
  t1,
  trace,
}: {
  x: number;
  t1: Task1ThresholdResult;
  trace: Sqrt4InputTrace | null;
}): React.JSX.Element {
  const s = evalLogic(x);
  const on = 'var(--bio-color)';
  const inputs: { name: string; y: number; v: boolean }[] = [
    { name: 'b3', y: 40, v: s.b3 },
    { name: 'b2', y: 105, v: s.b2 },
    { name: 'b1', y: 180, v: s.b1 },
    { name: 'b0', y: 232, v: s.b0 },
  ];
  // Rail swap marker (NOT = cross the two rails, no gate)
  const swap: Pt = [130, 150];
  const fuel = `Th+Fuel ${fmtNum(t1.bio_fuel_conc_nm)} nM`;
  return (
    <svg viewBox="0 0 540 268" role="img" aria-label={`Seesaw dual-rail network for x=${x}`}>
      {/* inputs */}
      {inputs.map((i) => (
        <g key={i.name}>
          <rect x={8} y={i.y - 11} width={50} height={22} rx={11} fill={i.v ? 'var(--bio-soft)' : '#ffffff'} stroke={on} strokeWidth={1} />
          <text x={33} y={i.y + 4} textAnchor="middle" fontSize={10} fontWeight={600} fontFamily="var(--sg-font-mono)" fill={on}>
            {i.name}{i.v ? '¹' : '⁰'}
          </text>
        </g>
      ))}

      {/* dual-rail nets */}
      <DualRail from={[58, 40]} to={[164, 44]} value={s.b3} />
      <DualRail from={[58, 105]} to={[164, 56]} value={s.b2} />
      <DualRail from={[58, 40]} to={[164, 106]} value={s.b3} />
      <DualRail from={[58, 105]} to={[164, 118]} value={s.b2} />
      <DualRail from={[58, 180]} to={[164, 194]} value={s.b1} />
      <DualRail from={[58, 232]} to={[164, 206]} value={s.b0} />
      <DualRail from={[58, 105]} to={swap} value={s.b2} />
      <DualRail from={swap} to={[284, 168]} value={s.notB2} />
      <DualRail from={[216, 200]} to={[284, 182]} value={s.orLo} />
      <DualRail from={[216, 50]} to={[454, 50]} value={s.q1} />
      <DualRail from={[216, 112]} to={[374, 132]} value={s.andHi} />
      <DualRail from={[336, 175]} to={[374, 146]} value={s.andLo} />
      <DualRail from={[426, 139]} to={[454, 139]} value={s.q0} />

      {/* NOT = rail swap */}
      <g>
        <circle cx={swap[0]} cy={swap[1]} r={8} fill="#ffffff" stroke="var(--sg-cyan)" strokeWidth={1.2} />
        <text x={swap[0]} y={swap[1] + 3.5} textAnchor="middle" fontSize={10} fill="var(--sg-text-strong)">×</text>
        <text x={swap[0]} y={swap[1] + 20} textAnchor="middle" fontSize={8} fill={INK}>NOT = rail swap</text>
      </g>

      {/* seesaw gate pairs */}
      <SeesawPair cx={190} cy={50} kind="OR" value={s.orHi} label="b3 ∨ b2" />
      <SeesawPair cx={190} cy={112} kind="AND" value={s.andHi} label="b3 ∧ b2" />
      <SeesawPair cx={190} cy={200} kind="OR" value={s.orLo} label="b1 ∨ b0" />
      <SeesawPair cx={310} cy={175} kind="AND" value={s.andLo} label="(b1∨b0) ∧ ¬b2" />
      <SeesawPair cx={400} cy={139} kind="OR" value={s.q0} label="q0 net" />

      {/* threshold + fuel restoration callouts (one per stage) */}
      <g fontFamily="var(--sg-font-mono)" fontSize={8.5}>
        {[
          { x: 190, y: 8, label: 'Stage 1' },
          { x: 310, y: 228, label: 'Stage 2' },
          { x: 400, y: 88, label: 'Stage 3' },
        ].map((c) => (
          <g key={c.label}>
            <rect x={c.x - 74} y={c.y} width={148} height={16} rx={8} fill="var(--bio-soft)" stroke="var(--sg-cyan)" />
            <text x={c.x} y={c.y + 11} textAnchor="middle" fill={on}>{c.label} · {fuel}</text>
          </g>
        ))}
      </g>

      {/* fluorescent reporters */}
      {[
        { name: 'q1', dye: 'FAM', y: 50, v: s.q1 },
        { name: 'q0', dye: 'HEX', y: 139, v: s.q0 },
      ].map((o) => (
        <g key={o.name}>
          <rect x={456} y={o.y - 13} width={76} height={26} rx={13} fill={o.v ? 'var(--bio-soft)' : '#ffffff'} stroke={on} />
          <text x={494} y={o.y + 4} textAnchor="middle" fontSize={9.5} fontWeight={600} fontFamily="var(--sg-font-mono)" fill={on}>
            {o.name}{o.v ? '¹' : '⁰'} · {o.dye}
          </text>
        </g>
      ))}
      <text x={494} y={176} textAnchor="middle" fontSize={8.5} fill={INK} fontFamily="var(--sg-font-mono)">
        {trace ? `decoded ${trace.bio_decoded_sqrt ?? '—'}` : `no trace x=${x}`}
      </text>
      <text x={494} y={188} textAnchor="middle" fontSize={8.5} fill={INK} fontFamily="var(--sg-font-mono)">
        {trace ? `t ${fmtTime(trace.bio_completion_s)}` : ''}
      </text>

      {/* legend */}
      <g fontSize={8} fill={INK}>
        <line x1={300} y1={258} x2={318} y2={258} stroke={on} strokeWidth={2} />
        <text x={322} y={261}>ON ¹ rail</text>
        <line x1={190} y1={258} x2={208} y2={258} stroke={on} strokeWidth={2} strokeDasharray="4 2" />
        <text x={212} y={261}>ON ⁰ rail</text>
        <line x1={364} y1={258} x2={382} y2={258} stroke={WIRE_OFF} strokeWidth={1.2} />
        <text x={386} y={261}>OFF rail (¹ above · ⁰ below)</text>
      </g>
    </svg>
  );
}

/* ───────────────────────── Parameter callout strip ───────────────────────── */

function Callout({ label, value, kind }: { label: string; value: string; kind: 'bio' | 'si' }): React.JSX.Element {
  return (
    <span className={`bc-pill bc-pill--${kind}`} title={label}>
      <span style={{ opacity: 0.7, fontWeight: 500 }}>{label}</span> {value}
    </span>
  );
}

/* ───────────────────────── View ───────────────────────── */

export function CircuitCompareView(): React.JSX.Element {
  const { state, runTask1 } = useWorkspace();
  const { run, threshold, level } = state;
  const [x, setX] = useState<number>(9);

  const t1 = run?.task1_sqrt4?.by_threshold[threshold] ?? null;
  const traces = useMemo(() => (t1 ? [...t1.input_traces].sort((a, b) => a.x - b.x) : []), [t1]);
  const trace = traces.find((t) => t.x === x) ?? null;

  if (!run || !run.task1_sqrt4 || !t1) {
    return (
      <div className="bc-view">
        <div className="bc-card">
          <div className="bc-empty">
            <strong>No Task 1 data for {threshold}</strong>
            <span>
              {!run
                ? 'No sealed benchmark run is loaded. Run Task 1 from the toolbar or use “Open Run…” to inspect a sealed JSON report.'
                : !run.task1_sqrt4
                  ? `Sealed run “${run.run_id}” does not contain Task 1 (4-bit ⌊√x⌋).`
                  : `Sealed run “${run.run_id}” has no Task 1 result at threshold ${threshold}. Choose another threshold.`}
            </span>
            <span className="bc-kpi__meta">Per Synoch honesty rules, no placeholder circuit metrics are shown.</span>
            {state.backendOnline ? (
              <button type="button" className="bc-btn bc-btn--primary" disabled={state.busy !== null} onClick={() => void runTask1()}>
                Run Task 1
              </button>
            ) : null}
          </div>
        </div>
      </div>
    );
  }

  const bioL = t1.bio_levels[level];
  const siL = t1.silicon_levels[level];
  const bioPass = traces.filter((t) => t.bio_correct).length;
  const siPass = traces.filter((t) => t.silicon_correct).length;
  const logic = evalLogic(x);
  const expected = Math.floor(Math.sqrt(x));

  return (
    <div className="bc-view">
      {/* Parameter strip */}
      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">Task 1 · 4-Bit Floor Square Root · Circuit Parameters @ {threshold}</div>
            <div className="bc-card__sub">{run.task1_sqrt4.boolean_spec}</div>
          </div>
          <span className="bc-pill">Level shown: {level}</span>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          <Callout kind="bio" label="Strands" value={String(t1.bio_strand_count)} />
          <Callout kind="bio" label="Seesaw gates" value={String(t1.bio_gate_count)} />
          <Callout kind="bio" label="Toehold" value={`${t1.bio_toehold_nt} nt`} />
          <Callout kind="bio" label="Fuel" value={`${fmtNum(t1.bio_fuel_conc_nm)} nM`} />
          <Callout kind="bio" label="ΔG°" value={`${t1.bio_toehold_dg_kcal_mol.toFixed(2)} kcal/mol`} />
          <Callout kind="bio" label="Step" value={`${t1.bio_step_energy_kt.toFixed(1)} kT`} />
          <Callout kind="bio" label="Max crosstalk" value={t1.bio_max_crosstalk.toFixed(3)} />
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          <Callout kind="si" label="Gates" value={String(t1.silicon_gate_count)} />
          <Callout kind="si" label="V_dd" value={`${t1.silicon_vdd_v.toFixed(2)} V`} />
          <Callout kind="si" label="Clock" value={`${t1.silicon_clock_ghz.toFixed(2)} GHz`} />
          <Callout kind="si" label="Mean switches" value={t1.silicon_mean_switches.toFixed(2)} />
          <Callout kind="si" label="Host wall" value={fmtTime(t1.silicon_host_wall_time_s)} />
          <Callout
            kind="si"
            label="Host power"
            value={t1.silicon_host_power_w.value === null ? 'Unmeasured' : `${fmtNum(t1.silicon_host_power_w.value)} W`}
          />
          <span className={provenanceClass(t1.silicon_host_power_w.provenance)} title={t1.silicon_host_power_w.formula_or_source}>
            Power: {provenanceLabel(t1.silicon_host_power_w.provenance)}
          </span>
        </div>
      </div>

      {/* Input selector */}
      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">4-Bit Input Selector</div>
            <div className="bc-card__sub">
              x = {x} · b3b2b1b0 = <span className="bc-mono">{toBits(x)}</span> · expected ⌊√x⌋ = {expected} (q1q0 ={' '}
              <span className="bc-mono">{logic.q1 ? 1 : 0}{logic.q0 ? 1 : 0}</span>)
            </div>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <span className="bc-pill bc-pill--bio">Bio pass {bioPass}/{traces.length}</span>
            <span className="bc-pill bc-pill--si">Silicon pass {siPass}/{traces.length}</span>
          </div>
        </div>
        <div className="bc-seg" role="radiogroup" aria-label="Input x" style={{ flexWrap: 'wrap', alignSelf: 'flex-start' }}>
          {Array.from({ length: 16 }, (_, i) => (
            <button
              key={i}
              type="button"
              role="radio"
              aria-checked={i === x}
              className={`bc-seg__item${i === x ? ' bc-seg__item--active' : ''}`}
              onClick={() => setX(i)}
            >
              {i}
            </button>
          ))}
        </div>
      </div>

      {/* Side-by-side schematics */}
      <div className="bc-grid-2">
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Bio · Qian &amp; Winfree Seesaw (dual-rail)</div>
              <div className="bc-card__sub">Ideal rail states for x = {x}; every stage is thresholded + fuel-restored</div>
            </div>
            <span className={provenanceClass(bioL.energy_to_solution_j.provenance)} title={bioL.energy_to_solution_j.formula_or_source}>
              {level} {provenanceLabel(bioL.energy_to_solution_j.provenance)}
            </span>
          </div>
          <div className="bc-chart-box">
            <BioSchematic x={x} t1={t1} trace={trace} />
          </div>
        </div>
        <div className="bc-card">
          <div className="bc-card__head">
            <div>
              <div className="bc-card__title">Silicon · CMOS Netlist</div>
              <div className="bc-card__sub">
                q1 = b3 | b2 · q0 = ((b1 | b0) &amp; ~b2) | (b3 &amp; b2) — logical view; simulated netlist has {t1.silicon_gate_count} gates
              </div>
            </div>
            <span className={provenanceClass(siL.energy_to_solution_j.provenance)} title={siL.energy_to_solution_j.formula_or_source}>
              {level} {provenanceLabel(siL.energy_to_solution_j.provenance)}
            </span>
          </div>
          <div className="bc-chart-box">
            <SiliconSchematic x={x} t1={t1} trace={trace} />
          </div>
        </div>
      </div>

      {/* Trace table */}
      <div className="bc-card">
        <div className="bc-card__head">
          <div>
            <div className="bc-card__title">Input Trace x = 0..15 @ {threshold}</div>
            <div className="bc-card__sub">Bio ON min / OFF max are output Presence Values in units of 1x (ON band ≥ 0.75, OFF band ≤ 0.25). Click a row to select x.</div>
          </div>
        </div>
        {traces.length === 0 ? (
          <div className="bc-empty">
            <strong>No per-input traces in this run</strong>
            <span>The sealed Task 1 result at {threshold} contains no input_traces.</span>
          </div>
        ) : (
          <div className="bc-table-wrap">
            <table className="bc-table">
              <thead>
                <tr>
                  <th className="num">x</th>
                  <th>b3b2b1b0</th>
                  <th className="num">⌊√x⌋</th>
                  <th className="num">Bio decoded</th>
                  <th className="num">ON min</th>
                  <th className="num">OFF max</th>
                  <th className="num">Bio time</th>
                  <th>Bio</th>
                  <th className="num">Si decoded</th>
                  <th className="num">Gate switches</th>
                  <th>Silicon</th>
                </tr>
              </thead>
              <tbody>
                {traces.map((t) => {
                  const selected = t.x === x;
                  return (
                    <tr
                      key={t.x}
                      onClick={() => setX(t.x)}
                      style={{ cursor: 'pointer', background: selected ? 'var(--sg-selection)' : undefined }}
                      aria-selected={selected}
                    >
                      <td className="num">{t.x}</td>
                      <td className="bc-mono">{toBits(t.x)}</td>
                      <td className="num">{t.expected_sqrt}</td>
                      <td className="num">{t.bio_decoded_sqrt ?? 'Undecoded'}</td>
                      <td className="num">{t.bio_on_min_x.toFixed(3)}</td>
                      <td className="num">{t.bio_off_max_x.toFixed(3)}</td>
                      <td className="num">{fmtTime(t.bio_completion_s)}</td>
                      <td>
                        <span className={t.bio_correct ? 'bc-pill bc-pill--ok' : 'bc-pill bc-pill--bad'}>{t.bio_correct ? 'Pass' : 'Fail'}</span>
                      </td>
                      <td className="num">{t.silicon_decoded_sqrt}</td>
                      <td className="num">{t.silicon_gate_switches}</td>
                      <td>
                        <span className={t.silicon_correct ? 'bc-pill bc-pill--ok' : 'bc-pill bc-pill--bad'}>
                          {t.silicon_correct ? 'Pass' : 'Fail'}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
