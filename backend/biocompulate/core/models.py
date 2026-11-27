"""Strict Pydantic v2 data models for Biocompulate benchmarks, safety, and honesty audits.

All models set ``extra="forbid"`` and validate finite numeric ranges so invalid or
adversarial inputs fail cleanly before reaching any simulator.
"""
from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from biocompulate.core.constants import (
    DEFAULT_CAVEAT,
    RUO_NOTICE,
    ProvenanceTag,
    SubstrateId,
    SystemLevel,
    ThresholdId,
)


def _check_finite(v: float | None) -> float | None:
    if v is None:
        return None
    if not math.isfinite(v):
        raise ValueError("Metric value must be finite (no NaN or Inf)")
    return float(v)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class MetricValue(StrictModel):
    """A single scalar measurement with explicit units, provenance, and source."""

    value: float | None = None
    unit: str
    provenance: ProvenanceTag
    formula_or_source: str

    @field_validator("value")
    @classmethod
    def _finite_value(cls, v: float | None) -> float | None:
        return _check_finite(v)


class LevelMetrics(StrictModel):
    """The 5 core comparative metrics evaluated at one strictly isolated SystemLevel."""

    level: SystemLevel
    substrate: SubstrateId
    threshold: ThresholdId
    energy_per_op_j: MetricValue
    time_to_solution_s: MetricValue
    energy_to_solution_j: MetricValue
    error_rate: MetricValue
    energy_delay_product_js: MetricValue
    operations_count: int = Field(ge=1)
    landauer_ratio: float | None = None  # energy_per_op_j / LANDAUER_J_PER_BIT_300K
    notes: str = ""

    @field_validator("landauer_ratio")
    @classmethod
    def _finite_ratio(cls, v: float | None) -> float | None:
        return _check_finite(v)


class LevelComparison(StrictModel):
    """Same-level Bio vs. Silicon comparison (L1↔L1, L2↔L2, or L3↔L3 only)."""

    level: SystemLevel
    threshold: ThresholdId
    bio_energy_to_solution_j: float | None
    silicon_energy_to_solution_j: float | None
    energy_ratio_bio_over_silicon: float | None
    bio_time_to_solution_s: float | None
    silicon_time_to_solution_s: float | None
    time_ratio_bio_over_silicon: float | None
    bio_edp_js: float | None
    silicon_edp_js: float | None
    energy_winner: Literal["bio_dna", "silicon_cmos", "tie", "indeterminate"]
    edp_winner: Literal["bio_dna", "silicon_cmos", "tie", "indeterminate"]
    summary: str


class OligoRecord(StrictModel):
    """A single synthetic DNA strand generated for simulation and biosecurity screening."""

    id: str = Field(min_length=1, max_length=96)
    role: str = Field(min_length=1, max_length=48)
    sequence: str = Field(min_length=4, max_length=200)
    length_nt: int = Field(ge=4, le=200)
    dg_kcal_mol: float | None = None
    tm_c: float | None = None


class Sqrt4InputTrace(StrictModel):
    """Per-input verification trace for one 4-bit input x in 0..15."""

    x: int = Field(ge=0, le=15)
    expected_sqrt: int = Field(ge=0, le=3)
    bio_decoded_sqrt: int | None = Field(default=None, ge=0, le=3)
    bio_correct: bool
    bio_on_min_x: float = Field(ge=0.0)
    bio_off_max_x: float = Field(ge=0.0)
    bio_completion_s: float = Field(gt=0.0)
    silicon_decoded_sqrt: int = Field(ge=0, le=3)
    silicon_correct: bool
    silicon_gate_switches: int = Field(ge=0)


class Task1ThresholdResult(StrictModel):
    """Complete Task 1 (4-bit sqrt) results at a single threshold T1/T2/T3."""

    threshold: ThresholdId
    bio_strand_count: int = Field(ge=1)
    bio_gate_count: int = Field(ge=1)
    bio_toehold_nt: int = Field(ge=4, le=10)
    bio_fuel_conc_nm: float = Field(gt=0.0)
    bio_toehold_dg_kcal_mol: float
    bio_step_energy_kt: float = Field(gt=0.0)
    bio_max_crosstalk: float = Field(ge=0.0, le=1.0)
    silicon_gate_count: int = Field(ge=1)
    silicon_mean_switches: float = Field(ge=0.0)
    silicon_vdd_v: float = Field(gt=0.0)
    silicon_clock_ghz: float = Field(gt=0.0)
    silicon_host_wall_time_s: float = Field(gt=0.0)
    silicon_host_power_w: MetricValue
    bio_levels: dict[SystemLevel, LevelMetrics]
    silicon_levels: dict[SystemLevel, LevelMetrics]
    comparisons: dict[SystemLevel, LevelComparison]
    input_traces: list[Sqrt4InputTrace] = Field(default_factory=list)


class Task1Result(StrictModel):
    """Aggregated Task 1 (4-bit square root) benchmark across T1, T2, T3."""

    task_id: Literal["task1_sqrt4"] = "task1_sqrt4"
    title: str = "4-Bit Floor Square Root (Sequential Digital Logic)"
    boolean_spec: str = "q1 = b3 | b2; q0 = ((b1 | b0) & ~b2) | (b3 & b2)"
    by_threshold: dict[ThresholdId, Task1ThresholdResult]
    oligos: list[OligoRecord] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class HamPathPoint(StrictModel):
    """Single graph size N measurement for Task 2 (Hamiltonian Path) at one threshold."""

    n_nodes: int = Field(ge=5, le=20)
    edge_count: int = Field(ge=4)
    threshold: ThresholdId
    # Bio (Adleman 1994)
    bio_candidate_paths: float = Field(ge=1.0)
    bio_required_strands: float = Field(ge=1.0)
    bio_dna_mass_g: float = Field(ge=0.0)
    bio_reaction_volume_l: float = Field(ge=0.0)
    bio_exceeds_bench_mass: bool
    bio_exceeds_earth_mass: bool
    bio_levels: dict[SystemLevel, LevelMetrics]
    # Silicon brute-force O(N!)
    silicon_bf_completed: bool
    silicon_bf_cap_reason: str | None = None
    silicon_bf_nodes_visited: int = Field(ge=0)
    silicon_bf_levels: dict[SystemLevel, LevelMetrics]
    # Silicon Held-Karp DP O(N^2 * 2^N)
    silicon_dp_completed: bool
    silicon_dp_states_evaluated: int = Field(ge=1)
    silicon_dp_levels: dict[SystemLevel, LevelMetrics]


class CrossoverSummary(StrictModel):
    """Crossover N* and DNA physical mass ceiling for one (threshold, level, silicon_algo)."""

    threshold: ThresholdId
    level: SystemLevel
    silicon_algorithm: Literal["brute_force", "held_karp_dp"]
    crossover_energy_n: int | None = None
    crossover_time_n: int | None = None
    crossover_edp_n: int | None = None
    dna_bench_mass_wall_n: int | None = None
    dna_earth_mass_wall_n: int | None = None
    interpretation: str


class Task2Result(StrictModel):
    """Aggregated Task 2 (Hamiltonian Path N=5..20) benchmark across T1, T2, T3."""

    task_id: Literal["task2_hampath"] = "task2_hampath"
    title: str = "Hamiltonian Path Search (Parallel Combinatorial Search)"
    n_min: int = Field(ge=5, le=20)
    n_max: int = Field(ge=5, le=20)
    by_threshold: dict[ThresholdId, list[HamPathPoint]]
    crossovers: list[CrossoverSummary] = Field(default_factory=list)
    oligos: list[OligoRecord] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class SafetyCheckItem(StrictModel):
    id: str
    pillar: Literal["biosecurity", "biosafety", "security_privacy", "provenance"]
    title: str
    status: Literal["pass", "warn", "fail"]
    measured: str
    limit: str


class SafetyReport(StrictModel):
    policy_version: str = "biocompulate-safety-v0.1"
    cleared: bool
    passed_count: int = Field(ge=0)
    warn_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    oligo_count_screened: int = Field(ge=0)
    checks: list[SafetyCheckItem]


class HonestyAudit(StrictModel):
    """Synoch scientific-honesty audit attached to every benchmark run."""

    non_mixing_levels_enforced: bool
    landauer_floor_checked: bool
    zero_pii_verified: bool
    provenance_counts: dict[str, int]
    unmeasured_items: list[str]
    disclosed_failures_or_limits: list[str]


class HostDescriptor(StrictModel):
    """Zero-PII hardware summary of the machine executing the simulation."""

    platform: str
    architecture: str
    cpu_model: str
    logical_cores: int = Field(ge=1)
    memory_gb: float = Field(gt=0.0)
    python_version: str
    powermetrics_status: Literal[
        "measured_sudo",
        "unmeasured_requires_sudo",
        "unmeasured_unsupported_os",
    ]


class ConstantsSnapshot(StrictModel):
    landauer_j_per_bit_300k: float
    kt_j_300k: float
    dna_temp_c: float
    mg2_mm: float


class BenchmarkRun(StrictModel):
    """Top-level sealed comparative benchmark artifact."""

    schema_version: Literal["biocompulate-v0.1"] = "biocompulate-v0.1"
    run_id: str = Field(min_length=1, max_length=128)
    created_utc: str
    seed: int = Field(ge=0, le=2_147_483_647)
    caveat: str = DEFAULT_CAVEAT
    ruo_notice: str = RUO_NOTICE
    host: HostDescriptor
    constants: ConstantsSnapshot
    task1_sqrt4: Task1Result | None = None
    task2_hampath: Task2Result | None = None
    safety: SafetyReport
    honesty_audit: HonestyAudit
    content_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


# ------------------------------------------------------------------
# API Request Models (strict security bounds against CPU/memory DoS)
# ------------------------------------------------------------------


class Task1Request(StrictModel):
    thresholds: list[ThresholdId] = Field(default_factory=lambda: ["T1", "T2", "T3"], min_length=1, max_length=3)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    ssa_shots: int = Field(default=32, ge=4, le=200)
    host_repeats: int = Field(default=2000, ge=100, le=50_000)


class Task2Request(StrictModel):
    thresholds: list[ThresholdId] = Field(default_factory=lambda: ["T1", "T2", "T3"], min_length=1, max_length=3)
    n_min: int = Field(default=5, ge=5, le=20)
    n_max: int = Field(default=20, ge=5, le=20)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    bf_step_cap: int = Field(default=250_000, ge=1_000, le=2_000_000)
    bf_time_cap_s: float = Field(default=0.25, gt=0.01, le=5.0)

    @field_validator("n_max")
    @classmethod
    def _order_bounds(cls, v: int, info: Any) -> int:
        n_min = info.data.get("n_min", 5)
        if v < n_min:
            raise ValueError("n_max must be >= n_min")
        return v


class FullSuiteRequest(StrictModel):
    thresholds: list[ThresholdId] = Field(default_factory=lambda: ["T1", "T2", "T3"], min_length=1, max_length=3)
    n_min: int = Field(default=5, ge=5, le=20)
    n_max: int = Field(default=20, ge=5, le=20)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    ssa_shots: int = Field(default=32, ge=4, le=200)
    bf_step_cap: int = Field(default=250_000, ge=1_000, le=2_000_000)
    bf_time_cap_s: float = Field(default=0.25, gt=0.01, le=5.0)

    @field_validator("n_max")
    @classmethod
    def _order_bounds(cls, v: int, info: Any) -> int:
        n_min = info.data.get("n_min", 5)
        if v < n_min:
            raise ValueError("n_max must be >= n_min")
        return v
