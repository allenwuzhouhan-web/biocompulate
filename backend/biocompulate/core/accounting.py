"""Strict non-mixing L1/L2/L3 energy accounting, crossover detection, and honesty audit.

Guarantees that Bio vs. Silicon comparisons NEVER cross system boundaries
(L1↔L1, L2↔L2, L3↔L3 only), checks every per-operation energy against the
300 K Landauer limit, and aggregates provenance & failure disclosures.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from biocompulate.core.constants import (
    CITATIONS,
    DEFAULT_OVERHEAD,
    DNA_AVG_NT_MASS_G_PER_MOL,
    EARTH_MASS_KG,
    LANDAUER_J_PER_BIT_300K,
    PRACTICAL_BENCH_MASS_G,
    THRESHOLDS,
    AVOGADRO,
    OverheadModel,
    ProvenanceTag,
    SubstrateId,
    SystemLevel,
    ThresholdId,
)
from biocompulate.core.models import (
    CrossoverSummary,
    HamPathPoint,
    HonestyAudit,
    LevelComparison,
    LevelMetrics,
    MetricValue,
    Task1Result,
    Task2Result,
)


class CrossLevelComparisonError(ValueError):
    """Raised whenever code attempts to compare metrics from two different system levels."""


def make_level_metrics(
    *,
    level: SystemLevel,
    substrate: SubstrateId,
    threshold: ThresholdId,
    operations_count: int,
    energy_per_op_j: float | None,
    energy_per_op_prov: ProvenanceTag,
    energy_per_op_src: str,
    time_to_solution_s: float | None,
    time_prov: ProvenanceTag,
    time_src: str,
    energy_to_solution_j: float | None,
    energy_total_prov: ProvenanceTag,
    energy_total_src: str,
    error_rate: float | None,
    error_prov: ProvenanceTag,
    error_src: str,
    notes: str = "",
) -> LevelMetrics:
    """Construct a validated LevelMetrics object with EDP and Landauer ratio."""
    if energy_per_op_j is not None and energy_per_op_j < LANDAUER_J_PER_BIT_300K * 0.99:
        raise ValueError(
            f"Physical violation: energy_per_op_j={energy_per_op_j:.3e} J falls below "
            f"Landauer limit ({LANDAUER_J_PER_BIT_300K:.3e} J at 300 K)."
        )

    edp_val: float | None = None
    edp_prov: ProvenanceTag = "unmeasured"
    if energy_to_solution_j is not None and time_to_solution_s is not None:
        edp_val = energy_to_solution_j * time_to_solution_s
        # Conservative provenance: if either factor is cited_literature, EDP inherits it
        if "cited_literature" in (energy_total_prov, time_prov):
            edp_prov = "cited_literature"
        elif "analytical" in (energy_total_prov, time_prov):
            edp_prov = "analytical"
        elif "simulated" in (energy_total_prov, time_prov):
            edp_prov = "simulated"
        else:
            edp_prov = "measured_host"

    landauer_ratio = (
        (energy_per_op_j / LANDAUER_J_PER_BIT_300K)
        if energy_per_op_j is not None
        else None
    )

    return LevelMetrics(
        level=level,
        substrate=substrate,
        threshold=threshold,
        energy_per_op_j=MetricValue(
            value=energy_per_op_j,
            unit="J/op",
            provenance=energy_per_op_prov,
            formula_or_source=energy_per_op_src,
        ),
        time_to_solution_s=MetricValue(
            value=time_to_solution_s,
            unit="s",
            provenance=time_prov,
            formula_or_source=time_src,
        ),
        energy_to_solution_j=MetricValue(
            value=energy_to_solution_j,
            unit="J",
            provenance=energy_total_prov,
            formula_or_source=energy_total_src,
        ),
        error_rate=MetricValue(
            value=error_rate,
            unit="fraction",
            provenance=error_prov,
            formula_or_source=error_src,
        ),
        energy_delay_product_js=MetricValue(
            value=edp_val,
            unit="J*s",
            provenance=edp_prov,
            formula_or_source="energy_to_solution_j * time_to_solution_s",
        ),
        operations_count=max(1, int(operations_count)),
        landauer_ratio=landauer_ratio,
        notes=notes,
    )


def build_bio_l1_l2_l3(
    *,
    threshold: ThresholdId,
    operations_count: int,
    step_energy_j: float,
    l1_total_energy_j: float,
    l1_total_src: str,
    time_to_solution_s: float,
    time_prov: ProvenanceTag,
    time_src: str,
    error_rate: float,
    error_prov: ProvenanceTag,
    error_src: str,
    total_strand_moles: float,
    avg_strand_length_nt: float,
    fuel_free_energy_j: float,
    overhead: OverheadModel = DEFAULT_OVERHEAD,
) -> dict[SystemLevel, LevelMetrics]:
    """Build strictly separated L1, L2, and L3 metrics for a DNA simulation."""
    ops = max(1, int(operations_count))

    l1 = make_level_metrics(
        level="L1",
        substrate="bio_dna",
        threshold=threshold,
        operations_count=ops,
        energy_per_op_j=step_energy_j,
        energy_per_op_prov="analytical",
        energy_per_op_src="SantaLucia |dG_toehold| + k_B*T*ln(C_fuel/C_ref)",
        time_to_solution_s=time_to_solution_s,
        time_prov=time_prov,
        time_src=time_src,
        energy_to_solution_j=l1_total_energy_j,
        energy_total_prov="simulated",
        energy_total_src=l1_total_src,
        error_rate=error_rate,
        error_prov=error_prov,
        error_src=error_src,
        notes="Physics boundary: strand hybridization free energy only (no thermal/optical/synthesis overhead).",
    )

    thermal_j = overhead.bio_thermal_control_w * time_to_solution_s
    optical_j = overhead.bio_fluorescence_reader_w * overhead.bio_readout_window_s
    l2_total = l1_total_energy_j + fuel_free_energy_j + thermal_j + optical_j
    l2 = make_level_metrics(
        level="L2",
        substrate="bio_dna",
        threshold=threshold,
        operations_count=ops,
        energy_per_op_j=l2_total / ops,
        energy_per_op_prov="cited_literature",
        energy_per_op_src=f"L2_total / ops; {CITATIONS['bio_l2_bench']}",
        time_to_solution_s=time_to_solution_s,
        time_prov=time_prov,
        time_src=time_src,
        energy_to_solution_j=l2_total,
        energy_total_prov="cited_literature",
        energy_total_src=f"L1 + fuel_dG ({fuel_free_energy_j:.3e} J) + thermal ({overhead.bio_thermal_control_w} W) + optical ({overhead.bio_fluorescence_reader_w} W * {overhead.bio_readout_window_s} s)",
        error_rate=error_rate,
        error_prov=error_prov,
        error_src=error_src,
        notes="Device boundary: includes excess fuel, benchtop temperature control, and fluorescence readout.",
    )

    # Single-use synthesized ssDNA embodied energy (nmol * nt * J/(nmol*nt))
    total_nmol = total_strand_moles * 1e9
    synth_j = total_nmol * avg_strand_length_nt * overhead.bio_synthesis_j_per_nmol_nt
    l3_total = l2_total + synth_j
    l3 = make_level_metrics(
        level="L3",
        substrate="bio_dna",
        threshold=threshold,
        operations_count=ops,
        energy_per_op_j=l3_total / ops,
        energy_per_op_prov="cited_literature",
        energy_per_op_src=f"L3_total / ops; {CITATIONS['oligo_synthesis']}",
        time_to_solution_s=time_to_solution_s,
        time_prov=time_prov,
        time_src=time_src,
        energy_to_solution_j=l3_total,
        energy_total_prov="cited_literature",
        energy_total_src=f"L2 + phosphoramidite synthesis ({total_nmol:.3e} nmol * {avg_strand_length_nt:.1f} nt * {overhead.bio_synthesis_j_per_nmol_nt} J/(nmol*nt))",
        error_rate=error_rate,
        error_prov=error_prov,
        error_src=error_src,
        notes="Lifecycle boundary: adds single-use oligonucleotide chemical synthesis embodied energy.",
    )
    return {"L1": l1, "L2": l2, "L3": l3}


def build_silicon_l1_l2_l3(
    *,
    threshold: ThresholdId,
    gate_switches: int,
    time_to_solution_s: float,
    time_prov: ProvenanceTag,
    time_src: str,
    error_rate: float,
    error_prov: ProvenanceTag,
    error_src: str,
    active_gate_count: int = 16,
    measured_pkg_power_w: float | None = None,
    overhead: OverheadModel = DEFAULT_OVERHEAD,
) -> dict[SystemLevel, LevelMetrics]:
    """Build strictly separated L1, L2, and L3 metrics for a Silicon CMOS run."""
    spec = THRESHOLDS[threshold]
    t2 = THRESHOLDS["T2"]
    ops = max(1, int(gate_switches))
    e_sw = spec.silicon_nominal_switch_j  # C_eff * V_dd^2
    l1_dyn = ops * e_sw
    # Subthreshold static leakage over the evaluation duration (netlist gates only)
    l1_leak = active_gate_count * (spec.silicon_static_power_per_gate_nw * 1e-9) * time_to_solution_s
    l1_total = l1_dyn + l1_leak

    l1 = make_level_metrics(
        level="L1",
        substrate="silicon_cmos",
        threshold=threshold,
        operations_count=ops,
        energy_per_op_j=l1_total / ops,
        energy_per_op_prov="analytical",
        energy_per_op_src=f"C_eff*V_dd^2 ({spec.silicon_c_eff_ff} fF * {spec.silicon_vdd_v} V^2) + gate subthreshold leakage; {CITATIONS['cmos_switch']}",
        time_to_solution_s=time_to_solution_s,
        time_prov=time_prov,
        time_src=time_src,
        energy_to_solution_j=l1_total,
        energy_total_prov="simulated",
        energy_total_src="gate_switches * C_eff * V_dd^2 + subthreshold_leakage",
        error_rate=error_rate,
        error_prov=error_prov,
        error_src=error_src,
        notes="Physics boundary: transistor gate charge/discharge and subthreshold leakage only.",
    )

    if measured_pkg_power_w is not None:
        pkg_w = measured_pkg_power_w
        l2_prov: ProvenanceTag = "measured_host"
        l2_src = f"Measured host package power ({pkg_w:.3f} W) * time_to_solution_s"
    else:
        dvfs_scale = ((spec.silicon_vdd_v / t2.silicon_vdd_v) ** 2) * (spec.silicon_clock_ghz / t2.silicon_clock_ghz)
        pkg_w = max(0.4, overhead.silicon_pkg_power_w_at_t2 * dvfs_scale)
        l2_prov = "cited_literature"
        l2_src = f"DVFS-scaled SoC package model ({pkg_w:.3f} W; powermetrics unmeasured without sudo) * time_to_solution_s"

    l2_total = max(l1_total, pkg_w * time_to_solution_s)
    l2 = make_level_metrics(
        level="L2",
        substrate="silicon_cmos",
        threshold=threshold,
        operations_count=ops,
        energy_per_op_j=l2_total / ops,
        energy_per_op_prov=l2_prov,
        energy_per_op_src=f"L2_total / ops ({l2_src})",
        time_to_solution_s=time_to_solution_s,
        time_prov=time_prov,
        time_src=time_src,
        energy_to_solution_j=l2_total,
        energy_total_prov=l2_prov,
        energy_total_src=l2_src,
        error_rate=error_rate,
        error_prov=error_prov,
        error_src=error_src,
        notes="Device boundary: full CPU package, memory, clock tree, and static leakage.",
    )

    embodied_j = overhead.silicon_embodied_power_w * time_to_solution_s
    l3_total = l2_total + embodied_j
    l3 = make_level_metrics(
        level="L3",
        substrate="silicon_cmos",
        threshold=threshold,
        operations_count=ops,
        energy_per_op_j=l3_total / ops,
        energy_per_op_prov="cited_literature",
        energy_per_op_src=f"L3_total / ops; {CITATIONS['wafer_embodied']}",
        time_to_solution_s=time_to_solution_s,
        time_prov=time_prov,
        time_src=time_src,
        energy_to_solution_j=l3_total,
        energy_total_prov="cited_literature",
        energy_total_src=f"L2 + amortized wafer fab ({overhead.silicon_embodied_power_w:.3f} W * time_to_solution_s); {CITATIONS['wafer_embodied']}",
        error_rate=error_rate,
        error_prov=error_prov,
        error_src=error_src,
        notes="Lifecycle boundary: adds wafer manufacturing embodied energy amortized over 15,000 active hours.",
    )
    return {"L1": l1, "L2": l2, "L3": l3}


def compare_same_level(bio: LevelMetrics, silicon: LevelMetrics) -> LevelComparison:
    """Compare Bio and Silicon strictly within the same SystemLevel and ThresholdId."""
    if bio.level != silicon.level:
        raise CrossLevelComparisonError(
            f"Forbidden cross-level comparison: Bio {bio.level} vs Silicon {silicon.level}."
        )
    if bio.threshold != silicon.threshold:
        raise CrossLevelComparisonError(
            f"Threshold mismatch: Bio {bio.threshold} vs Silicon {silicon.threshold}."
        )

    be = bio.energy_to_solution_j.value
    se = silicon.energy_to_solution_j.value
    bt = bio.time_to_solution_s.value
    st = silicon.time_to_solution_s.value
    bedp = bio.energy_delay_product_js.value
    sedp = silicon.energy_delay_product_js.value

    e_ratio = (be / se) if (be is not None and se is not None and se > 0) else None
    t_ratio = (bt / st) if (bt is not None and st is not None and st > 0) else None

    def _winner(a: float | None, b: float | None) -> str:
        if a is None or b is None:
            return "indeterminate"
        if abs(a - b) <= 1e-12 * max(abs(a), abs(b)):
            return "tie"
        return "bio_dna" if a < b else "silicon_cmos"

    e_win = _winner(be, se)
    edp_win = _winner(bedp, sedp)
    summary = (
        f"{bio.level} @ {bio.threshold}: Energy winner = {e_win}"
        + (f" (Bio/Si = {e_ratio:.2e}x)" if e_ratio is not None else "")
        + f"; EDP winner = {edp_win}."
    )
    return LevelComparison(
        level=bio.level,
        threshold=bio.threshold,
        bio_energy_to_solution_j=be,
        silicon_energy_to_solution_j=se,
        energy_ratio_bio_over_silicon=e_ratio,
        bio_time_to_solution_s=bt,
        silicon_time_to_solution_s=st,
        time_ratio_bio_over_silicon=t_ratio,
        bio_edp_js=bedp,
        silicon_edp_js=sedp,
        energy_winner=e_win,  # type: ignore[arg-type]
        edp_winner=edp_win,  # type: ignore[arg-type]
        summary=summary,
    )


def dna_mass_grams(strand_count: float, avg_length_nt: float) -> float:
    """Convert total ssDNA strand copies to mass in grams via Avogadro's constant."""
    moles = strand_count / AVOGADRO
    return moles * avg_length_nt * DNA_AVG_NT_MASS_G_PER_MOL


def compute_hampath_crossovers(
    by_threshold: dict[ThresholdId, list[HamPathPoint]],
) -> list[CrossoverSummary]:
    """Identify the smallest N where Bio beats Silicon (and DNA physical mass walls)."""
    summaries: list[CrossoverSummary] = []
    for threshold, points in by_threshold.items():
        ordered = sorted(points, key=lambda p: p.n_nodes)
        bench_wall_n = next((p.n_nodes for p in ordered if p.bio_exceeds_bench_mass), None)
        earth_wall_n = next((p.n_nodes for p in ordered if p.bio_exceeds_earth_mass), None)

        for level in ("L1", "L2", "L3"):
            for algo_key in ("brute_force", "held_karp_dp"):
                def _sustained_and_transient(metric_attr: str) -> tuple[int | None, list[int]]:
                    """Return (sustained_n_star, winning_ns).

                    A sustained crossover N* requires Bio < Silicon for EVERY point
                    with n_nodes >= N* through the end of the sweep, preventing
                    transient small-N advantages (e.g. N=5..6) from masquerading as
                    asymptotic crossovers.
                    """
                    wins: list[int] = []
                    outcomes: list[tuple[int, bool]] = []
                    for p in ordered:
                        b = p.bio_levels[level]
                        s = p.silicon_bf_levels[level] if algo_key == "brute_force" else p.silicon_dp_levels[level]
                        bv = getattr(b, metric_attr).value
                        sv = getattr(s, metric_attr).value
                        won = (bv is not None and sv is not None and bv < sv)
                        outcomes.append((p.n_nodes, won))
                        if won:
                            wins.append(p.n_nodes)
                    if not outcomes or not outcomes[-1][1]:
                        return None, wins
                    # Walk backward from n_max while Bio keeps winning continuously
                    idx = len(outcomes) - 1
                    while idx > 0 and outcomes[idx - 1][1]:
                        idx -= 1
                    return outcomes[idx][0], wins

                cross_e, wins_e = _sustained_and_transient("energy_to_solution_j")
                cross_t, _wins_t = _sustained_and_transient("time_to_solution_s")
                cross_edp, _wins_edp = _sustained_and_transient("energy_delay_product_js")

                interp_parts = [f"{threshold}/{level} vs {algo_key}:"]
                if cross_e is not None:
                    interp_parts.append(f"sustained energy win from N={cross_e}..{ordered[-1].n_nodes}")
                elif wins_e:
                    interp_parts.append(
                        f"no sustained energy crossover (Bio lower only transiently at N={min(wins_e)}..{max(wins_e)})"
                    )
                else:
                    interp_parts.append("no energy crossover in range")
                interp_parts.append(
                    f"sustained time crossover at N={cross_t}" if cross_t is not None else "no sustained time crossover in range"
                )
                if bench_wall_n is not None:
                    interp_parts.append(f"DNA exceeds {PRACTICAL_BENCH_MASS_G:g} g bench mass at N={bench_wall_n}")
                if earth_wall_n is not None:
                    interp_parts.append(f"DNA exceeds Earth mass ({EARTH_MASS_KG:.2e} kg) at N={earth_wall_n}")

                summaries.append(
                    CrossoverSummary(
                        threshold=threshold,
                        level=level,  # type: ignore[arg-type]
                        silicon_algorithm=algo_key,  # type: ignore[arg-type]
                        crossover_energy_n=cross_e,
                        crossover_time_n=cross_t,
                        crossover_edp_n=cross_edp,
                        dna_bench_mass_wall_n=bench_wall_n,
                        dna_earth_mass_wall_n=earth_wall_n,
                        interpretation="; ".join(interp_parts) + ".",
                    )
                )
    return summaries


def build_honesty_audit(
    *,
    task1: Task1Result | None,
    task2: Task2Result | None,
    powermetrics_status: str,
    zero_pii_verified: bool,
) -> HonestyAudit:
    """Compile a Synoch honesty audit counting provenances, unmeasured items, and limits."""
    counts: Counter[str] = Counter()
    unmeasured: list[str] = [
        "Wet-lab DNA synthesis, kinetics, and fluorescence assay (all DNA results are in-silico simulations)."
    ]
    if powermetrics_status != "measured_sudo":
        unmeasured.append(f"Host Apple Silicon package power via powermetrics ({powermetrics_status}).")

    disclosures: list[str] = []

    def _tally_level(lm: LevelMetrics) -> None:
        for mv in (
            lm.energy_per_op_j,
            lm.time_to_solution_s,
            lm.energy_to_solution_j,
            lm.error_rate,
            lm.energy_delay_product_js,
        ):
            counts[mv.provenance] += 1

    if task1 is not None:
        for tid, res in task1.by_threshold.items():
            counts[res.silicon_host_power_w.provenance] += 1
            for lm in res.bio_levels.values():
                _tally_level(lm)
            for lm in res.silicon_levels.values():
                _tally_level(lm)
            bio_err = res.bio_levels["L1"].error_rate.value
            if bio_err is not None and bio_err > 0.05:
                disclosures.append(
                    f"Task 1 Bio @ {tid}: elevated stochastic/leak error rate = {bio_err * 100:.1f}%."
                )

    if task2 is not None:
        for tid, points in task2.by_threshold.items():
            capped_ns = [p.n_nodes for p in points if not p.silicon_bf_completed]
            if capped_ns:
                disclosures.append(
                    f"Task 2 Silicon brute-force @ {tid}: reached safety step/time budget at N={min(capped_ns)}..{max(capped_ns)} (extrapolated/capped honestly)."
                )
            bench_ns = [p.n_nodes for p in points if p.bio_exceeds_bench_mass]
            if bench_ns:
                disclosures.append(
                    f"Task 2 Bio DNA @ {tid}: exceeds 1 g benchtop oligo mass limit starting at N={min(bench_ns)}."
                )
            for p in points:
                for lm in p.bio_levels.values():
                    _tally_level(lm)
                for lm in p.silicon_bf_levels.values():
                    _tally_level(lm)
                for lm in p.silicon_dp_levels.values():
                    _tally_level(lm)

    return HonestyAudit(
        non_mixing_levels_enforced=True,
        landauer_floor_checked=True,
        zero_pii_verified=zero_pii_verified,
        provenance_counts=dict(counts),
        unmeasured_items=unmeasured,
        disclosed_failures_or_limits=disclosures,
    )
