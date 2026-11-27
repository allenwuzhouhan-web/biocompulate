"""Simulation orchestrator tying Codex's 4 kernels to Neon's accounting, safety, and sealing."""
from __future__ import annotations

import math

from biocompulate.core.constants import ThresholdId
from biocompulate.core.models import (
    BenchmarkRun,
    HamPathPoint,
    OligoRecord,
    Sqrt4InputTrace,
    Task1Result,
    Task1ThresholdResult,
    Task2Result,
)
from biocompulate.sim import bio_hampath, bio_sqrt4, silicon_hampath, silicon_sqrt4
from biocompulate.sim.interfaces import (
    SimulatorNotImplementedError,
    assemble_task1_result,
    assemble_task2_result,
    finalize_and_seal_run,
)


def simulator_readiness() -> dict[str, bool]:
    return {
        "bio_sqrt4": bool(getattr(bio_sqrt4, "IMPLEMENTED", False)),
        "silicon_sqrt4": bool(getattr(silicon_sqrt4, "IMPLEMENTED", False)),
        "bio_hampath": bool(getattr(bio_hampath, "IMPLEMENTED", False)),
        "silicon_hampath": bool(getattr(silicon_hampath, "IMPLEMENTED", False)),
    }


def run_task1(
    thresholds: list[ThresholdId] | None = None,
    *,
    seed: int = 42,
    ssa_shots: int = 32,
    host_repeats: int = 2000,
    measured_pkg_power_w: float | None = None,
) -> Task1Result:
    selected: list[ThresholdId] = thresholds or ["T1", "T2", "T3"]
    by_threshold: dict[ThresholdId, Task1ThresholdResult] = {}
    oligos_by_id: dict[str, OligoRecord] = {}

    for tid in selected:
        bio_out, oligos = bio_sqrt4.simulate_bio_sqrt4(tid, seed=seed, ssa_shots=ssa_shots)
        for o in oligos:
            oligos_by_id[o.id] = o
        si_out = silicon_sqrt4.simulate_silicon_sqrt4(
            tid,
            host_repeats=host_repeats,
            measured_pkg_power_w=measured_pkg_power_w,
        )

        traces: list[Sqrt4InputTrace] = []
        bio_per = bio_out.get("per_input", {})
        si_per = si_out.get("per_input", {})
        for x in range(16):
            bp = bio_per[x]
            sp = si_per[x]
            traces.append(
                Sqrt4InputTrace(
                    x=x,
                    expected_sqrt=math.isqrt(x),
                    bio_decoded_sqrt=bp["decoded_sqrt"],
                    bio_correct=bool(bp["correct"]),
                    bio_on_min_x=float(bp["on_min_x"]),
                    bio_off_max_x=float(bp["off_max_x"]),
                    bio_completion_s=float(bp["completion_s"]),
                    silicon_decoded_sqrt=int(sp["decoded_sqrt"]),
                    silicon_correct=bool(sp["correct"]),
                    silicon_gate_switches=int(sp["gate_switches"]),
                )
            )

        by_threshold[tid] = Task1ThresholdResult(
            threshold=tid,
            bio_strand_count=int(bio_out["strand_count"]),
            bio_gate_count=int(bio_out["gate_count"]),
            bio_toehold_nt=int(bio_out["toehold_nt"]),
            bio_fuel_conc_nm=float(bio_out["fuel_conc_nm"]),
            bio_toehold_dg_kcal_mol=float(bio_out["toehold_dg_kcal_mol"]),
            bio_step_energy_kt=float(bio_out["step_energy_kt"]),
            bio_max_crosstalk=float(bio_out["max_crosstalk"]),
            silicon_gate_count=int(si_out["gate_count"]),
            silicon_mean_switches=float(si_out["mean_switches"]),
            silicon_vdd_v=float(si_out["vdd_v"]),
            silicon_clock_ghz=float(si_out["clock_ghz"]),
            silicon_host_wall_time_s=float(si_out["host_wall_time_s"]),
            silicon_host_power_w=si_out["host_power_w"],
            bio_levels=bio_out["levels"],
            silicon_levels=si_out["levels"],
            comparisons={},
            input_traces=traces,
        )

    return assemble_task1_result(
        by_threshold=by_threshold,
        oligos=list(oligos_by_id.values()),
        notes=[
            "Task 1 compares Qian & Winfree (2011) dual-rail seesaw 4-bit sqrt against an equivalent CMOS combinational gate netlist across all 16 inputs.",
        ],
    )


def run_task2(
    thresholds: list[ThresholdId] | None = None,
    *,
    n_min: int = 5,
    n_max: int = 20,
    seed: int = 42,
    bf_step_cap: int = 250_000,
    bf_time_cap_s: float = 0.25,
    measured_pkg_power_w: float | None = None,
) -> Task2Result:
    selected: list[ThresholdId] = thresholds or ["T1", "T2", "T3"]
    by_threshold: dict[ThresholdId, list[HamPathPoint]] = {}
    oligos_by_id: dict[str, OligoRecord] = {}

    for tid in selected:
        bio_map, oligos = bio_hampath.simulate_bio_hampath(tid, n_min=n_min, n_max=n_max, seed=seed)
        for o in oligos:
            oligos_by_id[o.id] = o
        si_map = silicon_hampath.simulate_silicon_hampath(
            tid,
            n_min=n_min,
            n_max=n_max,
            seed=seed,
            bf_step_cap=bf_step_cap,
            bf_time_cap_s=bf_time_cap_s,
            measured_pkg_power_w=measured_pkg_power_w,
        )

        points: list[HamPathPoint] = []
        for n in range(n_min, n_max + 1):
            b = bio_map[n]
            s = si_map[n]
            points.append(
                HamPathPoint(
                    n_nodes=n,
                    edge_count=int(b["edge_count"]),
                    threshold=tid,
                    bio_candidate_paths=float(b["candidate_paths"]),
                    bio_required_strands=float(b["required_strands"]),
                    bio_dna_mass_g=float(b["dna_mass_g"]),
                    bio_reaction_volume_l=float(b["reaction_volume_l"]),
                    bio_exceeds_bench_mass=bool(b["exceeds_bench_mass"]),
                    bio_exceeds_earth_mass=bool(b["exceeds_earth_mass"]),
                    bio_levels=b["levels"],
                    silicon_bf_completed=bool(s["bf_completed"]),
                    silicon_bf_cap_reason=s.get("bf_cap_reason"),
                    silicon_bf_nodes_visited=int(s["bf_nodes_visited"]),
                    silicon_bf_levels=s["bf_levels"],
                    silicon_dp_completed=bool(s["dp_completed"]),
                    silicon_dp_states_evaluated=int(s["dp_states_evaluated"]),
                    silicon_dp_levels=s["dp_levels"],
                )
            )
        by_threshold[tid] = points

    return assemble_task2_result(
        n_min=n_min,
        n_max=n_max,
        by_threshold=by_threshold,
        oligos=list(oligos_by_id.values()),
        notes=[
            "Task 2 compares Adleman (1994) parallel DNA search against Silicon brute-force O(N!) and Held-Karp DP O(N^2*2^N) from N=5 to 20.",
        ],
    )


def run_full_benchmark(
    *,
    run_id: str = "paper-draft-v1",
    thresholds: list[ThresholdId] | None = None,
    n_min: int = 5,
    n_max: int = 20,
    seed: int = 42,
    ssa_shots: int = 32,
    bf_step_cap: int = 250_000,
    bf_time_cap_s: float = 0.25,
) -> BenchmarkRun:
    t1 = run_task1(thresholds=thresholds, seed=seed, ssa_shots=ssa_shots)
    t2 = run_task2(
        thresholds=thresholds,
        n_min=n_min,
        n_max=n_max,
        seed=seed,
        bf_step_cap=bf_step_cap,
        bf_time_cap_s=bf_time_cap_s,
    )
    return finalize_and_seal_run(run_id=run_id, seed=seed, task1=t1, task2=t2)


__all__ = [
    "SimulatorNotImplementedError",
    "run_full_benchmark",
    "run_task1",
    "run_task2",
    "simulator_readiness",
]
