/**
 * Strict TypeScript mirrors of biocompulate-v0.1 backend Pydantic models & JSON schema.
 * Owned by Neon; consumed by all Chrome & View components.
 */

export type ThresholdId = 'T1' | 'T2' | 'T3';
export type SystemLevel = 'L1' | 'L2' | 'L3';
export type SubstrateId = 'bio_dna' | 'silicon_cmos';
export type ProvenanceTag =
  | 'simulated'
  | 'measured_host'
  | 'analytical'
  | 'cited_literature'
  | 'unmeasured';

export type TabId = 'overview' | 'circuits' | 'energy' | 'crossover' | 'provenance';

export interface MetricValue {
  value: number | null;
  unit: string;
  provenance: ProvenanceTag;
  formula_or_source: string;
}

export interface LevelMetrics {
  level: SystemLevel;
  substrate: SubstrateId;
  threshold: ThresholdId;
  energy_per_op_j: MetricValue;
  time_to_solution_s: MetricValue;
  energy_to_solution_j: MetricValue;
  error_rate: MetricValue;
  energy_delay_product_js: MetricValue;
  operations_count: number;
  landauer_ratio: number | null;
  notes: string;
}

export interface LevelComparison {
  level: SystemLevel;
  threshold: ThresholdId;
  bio_energy_to_solution_j: number | null;
  silicon_energy_to_solution_j: number | null;
  energy_ratio_bio_over_silicon: number | null;
  bio_time_to_solution_s: number | null;
  silicon_time_to_solution_s: number | null;
  time_ratio_bio_over_silicon: number | null;
  bio_edp_js: number | null;
  silicon_edp_js: number | null;
  energy_winner: 'bio_dna' | 'silicon_cmos' | 'tie' | 'indeterminate';
  edp_winner: 'bio_dna' | 'silicon_cmos' | 'tie' | 'indeterminate';
  summary: string;
}

export interface OligoRecord {
  id: string;
  role: string;
  sequence: string;
  length_nt: number;
  dg_kcal_mol: number | null;
  tm_c: number | null;
}

export interface Sqrt4InputTrace {
  x: number;
  expected_sqrt: number;
  bio_decoded_sqrt: number | null;
  bio_correct: boolean;
  bio_on_min_x: number;
  bio_off_max_x: number;
  bio_completion_s: number;
  silicon_decoded_sqrt: number;
  silicon_correct: boolean;
  silicon_gate_switches: number;
}

export interface Task1ThresholdResult {
  threshold: ThresholdId;
  bio_strand_count: number;
  bio_gate_count: number;
  bio_toehold_nt: number;
  bio_fuel_conc_nm: number;
  bio_toehold_dg_kcal_mol: number;
  bio_step_energy_kt: number;
  bio_max_crosstalk: number;
  silicon_gate_count: number;
  silicon_mean_switches: number;
  silicon_vdd_v: number;
  silicon_clock_ghz: number;
  silicon_host_wall_time_s: number;
  silicon_host_power_w: MetricValue;
  bio_levels: Record<SystemLevel, LevelMetrics>;
  silicon_levels: Record<SystemLevel, LevelMetrics>;
  comparisons: Record<SystemLevel, LevelComparison>;
  input_traces: Sqrt4InputTrace[];
}

export interface Task1Result {
  task_id: 'task1_sqrt4';
  title: string;
  boolean_spec: string;
  by_threshold: Partial<Record<ThresholdId, Task1ThresholdResult>>;
  oligos: OligoRecord[];
  notes: string[];
}

export interface HamPathPoint {
  n_nodes: number;
  edge_count: number;
  threshold: ThresholdId;
  bio_candidate_paths: number;
  bio_required_strands: number;
  bio_dna_mass_g: number;
  bio_reaction_volume_l: number;
  bio_exceeds_bench_mass: boolean;
  bio_exceeds_earth_mass: boolean;
  bio_levels: Record<SystemLevel, LevelMetrics>;
  silicon_bf_completed: boolean;
  silicon_bf_cap_reason: string | null;
  silicon_bf_nodes_visited: number;
  silicon_bf_levels: Record<SystemLevel, LevelMetrics>;
  silicon_dp_completed: boolean;
  silicon_dp_states_evaluated: number;
  silicon_dp_levels: Record<SystemLevel, LevelMetrics>;
}

export interface CrossoverSummary {
  threshold: ThresholdId;
  level: SystemLevel;
  silicon_algorithm: 'brute_force' | 'held_karp_dp';
  crossover_energy_n: number | null;
  crossover_time_n: number | null;
  crossover_edp_n: number | null;
  dna_bench_mass_wall_n: number | null;
  dna_earth_mass_wall_n: number | null;
  interpretation: string;
}

export interface Task2Result {
  task_id: 'task2_hampath';
  title: string;
  n_min: number;
  n_max: number;
  by_threshold: Partial<Record<ThresholdId, HamPathPoint[]>>;
  crossovers: CrossoverSummary[];
  oligos: OligoRecord[];
  notes: string[];
}

export interface SafetyCheckItem {
  id: string;
  pillar: 'biosecurity' | 'biosafety' | 'security_privacy' | 'provenance';
  title: string;
  status: 'pass' | 'warn' | 'fail';
  measured: string;
  limit: string;
}

export interface SafetyReport {
  policy_version: string;
  cleared: boolean;
  passed_count: number;
  warn_count: number;
  failed_count: number;
  oligo_count_screened: number;
  checks: SafetyCheckItem[];
}

export interface HonestyAudit {
  non_mixing_levels_enforced: boolean;
  landauer_floor_checked: boolean;
  zero_pii_verified: boolean;
  provenance_counts: Record<string, number>;
  unmeasured_items: string[];
  disclosed_failures_or_limits: string[];
}

export interface HostDescriptor {
  platform: string;
  architecture: string;
  cpu_model: string;
  logical_cores: number;
  memory_gb: number;
  python_version: string;
  powermetrics_status: 'measured_sudo' | 'unmeasured_requires_sudo' | 'unmeasured_unsupported_os';
}

export interface ConstantsSnapshot {
  landauer_j_per_bit_300k: number;
  kt_j_300k: number;
  dna_temp_c: number;
  mg2_mm: number;
}

export interface BenchmarkRun {
  schema_version: 'biocompulate-v0.1';
  run_id: string;
  created_utc: string;
  seed: number;
  caveat: string;
  ruo_notice: string;
  host: HostDescriptor;
  constants: ConstantsSnapshot;
  task1_sqrt4: Task1Result | null;
  task2_hampath: Task2Result | null;
  safety: SafetyReport;
  honesty_audit: HonestyAudit;
  content_sha256: string;
}

export interface SavedRunIndexItem {
  slug: string;
  run_id: string;
  created_utc: string | null;
  has_task1: boolean;
  has_task2: boolean;
  safety_cleared: boolean;
  seal_verified: boolean;
}

export interface HealthResponse {
  ok: boolean;
  version: string;
  schema_version: string;
  host: HostDescriptor;
  simulators: {
    bio_sqrt4: boolean;
    silicon_sqrt4: boolean;
    bio_hampath: boolean;
    silicon_hampath: boolean;
  };
  caveat: string;
  ruo_notice: string;
}
