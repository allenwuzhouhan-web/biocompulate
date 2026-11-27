"""Reduced dual-rail seesaw circuit, after doi:10.1126/science.1200520.

The recognition addresses are synthetic. Each rail has a summing gate, fast
stoichiometric threshold sink and fuel-driven restoration gate. The stochastic
state is the concentration of the gates and reporters, not a Boolean oracle.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import replace
from typing import Any, NamedTuple

import numpy as np

from biocompulate.core.accounting import build_bio_l1_l2_l3
from biocompulate.core.constants import (
    AVOGADRO, DEFAULT_CAVEAT, RUO_NOTICE, DEFAULT_OVERHEAD, THRESHOLDS, OverheadModel, ThresholdId,
)
from biocompulate.core.models import OligoRecord
from biocompulate.core.safety import SafetyViolationError, screen_oligos
from biocompulate.core.thermodynamics import (
    binding_step_energy_j, duplex_dg_kcal_mol, duplex_tm_c, has_homopolymer,
    max_pairwise_crosstalk, reverse_complement, toehold_strand_displacement_rate,
)

IMPLEMENTED = True
TOEHOLD = "GCGTATA"  # Nested 4/6/7-nt prefixes (~7.8 / 13.2 / 16.9 kT) sharing recognition addresses.
DEADLINE_S = 10 * 3600.0  # Common observation budget, cf. square-root traces in Fig. S11.
LEAK_M_INV_S = 3.0       # Benchmark assumption within the specified 1–5 / M / s.
INPUT_SINK_X = 0.1
INPUTS = tuple(f"b{b}_R{r}" for b in range(4) for r in (0, 1))
OUTPUTS = ("q1_R0", "q1_R1", "q0_R0", "q0_R1")


def assay_overhead(assays: int) -> OverheadModel:
    """Use the canonical shared L3 synthesis constant (12 J/(nmol*nt) = ~240-360 kJ/umol oligo)."""
    return replace(DEFAULT_OVERHEAD, bio_readout_window_s=assays * DEFAULT_OVERHEAD.bio_readout_window_s)


def recognition_domains(count: int, length: int, seed: int) -> list[str]:
    """Seeded addresses with distinct long binding tracts and seam-safe ends."""
    rng = random.Random(seed)
    domains: list[str] = []
    occupied: set[str] = set()
    width = length // 2 + 1
    for _ in range(50_000):
        seq = "".join(rng.choices("ACGT", k=length))
        if has_homopolymer(seq) or seq[0] == seq[1] or seq[-1] == seq[-2]:
            continue
        if not 0.3 <= (seq.count("C") + seq.count("G")) / length <= 0.7:
            continue
        tracts = {seq[i:i + width] for i in range(length - width + 1)}
        anti = {reverse_complement(t) for t in tracts}
        if occupied.isdisjoint(tracts | anti) and tracts.isdisjoint(anti):
            domains.append(seq)
            occupied.update(tracts | anti)
            if len(domains) == count:
                return domains
    raise ValueError("Could not allocate distinct recognition domains.")


def oligo_record(name: str, role: str, sequence: str) -> OligoRecord:
    return OligoRecord(
        id=name, role=role, sequence=sequence, length_nt=len(sequence),
        dg_kcal_mol=duplex_dg_kcal_mol(sequence), tm_c=duplex_tm_c(sequence),
    )


def check_library(records: list[OligoRecord]) -> None:
    """Screen the assembled physical strands, including every domain seam."""
    if any(has_homopolymer(r.sequence) for r in records):
        raise SafetyViolationError("A physical strand contains a four-base homopolymer.")
    for check in screen_oligos(records):
        if check.status == "fail":
            raise SafetyViolationError(f"{check.id} blocked the oligo library.")


class Rail(NamedTuple):
    name: str
    left: str
    right: str
    threshold_x: float


def _circuit() -> list[Rail]:
    gates = (("q1", "OR", "b3", "b2"), ("lo", "OR", "b1", "b0"),
             ("mid", "AND", "lo", "!b2"), ("hi", "AND", "b3", "b2"),
             ("q0", "OR", "mid", "hi"))
    rails = []
    for name, op, left, right in gates:
        for bit in (0, 1):
            # De Morgan dual on rail 0. NOT is a wire swap.
            parents = [f"{p.lstrip('!')}_R{bit ^ int(p.startswith('!'))}" for p in (left, right)]
            and_rail = (op == "AND") == bool(bit)
            rails.append(Rail(f"{name}_R{bit}", *parents, 1.5 if and_rail else 0.5))
    return rails


def _library(rails: list[Rail], threshold: ThresholdId, seed: int):
    spec = THRESHOLDS[threshold]
    toe = TOEHOLD[:spec.dna_toehold_nt]
    names = [*INPUTS, *(r.name for r in rails), *("sum_" + r.name for r in rails),
             *("rep_" + o for o in OUTPUTS), "fuel"]
    domains = dict(zip(names, recognition_domains(len(names), 15, seed), strict=True))
    inventory: dict[str, OligoRecord] = {}
    stock_nm: Counter[str] = Counter()
    fanout = Counter(p for r in rails for p in (r.left, r.right))
    fanout.update(OUTPUTS)
    std_nm = spec.dna_std_conc_nm

    def stock(label: str, role: str, seq: str, nm: float) -> None:
        # The same protector can be present in more than one initial complex.
        stock_nm[seq] += nm
        if seq not in inventory:
            inventory[seq] = oligo_record(f"{threshold}_{label}", role, seq)

    def wire(src: str, dst: str, nm: float) -> None:
        label = ("IN_" if src in INPUTS else "wire_") + src + "_to_" + dst
        stock(label, "input" if src in INPUTS else "signal",
              domains[src] + toe + domains[dst], nm)

    def sink(src: str, dst: str, capacity_x: float) -> None:
        # Upon capture the incoming wire and the bottom strand form waste.
        nm = capacity_x * std_nm
        stock(f"sink_{src}_{dst}", "threshold_capture",
              reverse_complement(domains[src][-5:] + toe + domains[dst]), nm)
        stock(f"protect_{dst}", "threshold_protector", domains[dst], nm)

    for rail in rails:
        mix = "sum_" + rail.name
        for src in (rail.left, rail.right):
            wire(src, mix, std_nm * (0.5 if src in INPUTS else 1.0))
            sink(src, mix, INPUT_SINK_X)
        wire(mix, rail.name, 2 * std_nm)
        sink(mix, rail.name, rail.threshold_x)
        for address, capacity in ((mix, 2), (rail.name, fanout[rail.name])):
            stock("gate_" + address, "gate_base",
                  reverse_complement(toe + domains[address] + toe), capacity * std_nm)
        stock("fuel_" + rail.name, "fuel", domains[rail.name] + toe + domains["fuel"],
              fanout[rail.name] * spec.dna_fuel_conc_nm)
    for out in OUTPUTS:
        sink_name = "rep_" + out
        wire(out, sink_name, std_nm)
        stock(out + "_reporter", "reporter", reverse_complement(toe + domains[sink_name]), std_nm)
        stock(out + "_quencher", "reporter_incumbent", domains[sink_name], std_nm)
    records = list(inventory.values())
    check_library(records)
    return records, stock_nm, np.array([fanout[r.name] for r in rails]), list(domains.values())


def _kinetics(rails: list[Rail], fanout: np.ndarray, threshold: ThresholdId,
              seed: int, shots: int, dg: float, energy_kt: float):
    """Euler–Maruyama chemical Langevin integration in 1x concentration units.

    For each reversible channel dX=(a+ - a-)dt + sqrt((a+ + a-)dt/N_1x)dW.
    Fast threshold binding is eliminated by stoichiometric subtraction. Noise
    is intrinsic molecule-count noise in the specified 50 uL assay.
    """
    spec = THRESHOLDS[threshold]
    rng = np.random.default_rng(seed)
    std_m = spec.dna_std_conc_nm * 1e-9
    copies = std_m * DEFAULT_OVERHEAD.bio_assay_volume_ul * 1e-6 * AVOGADRO
    kf = toehold_strand_displacement_rate(dg)
    exchange = kf * std_m
    gain = kf * spec.dna_fuel_conc_nm * 1e-9
    reverse = exchange * math.exp(-energy_kt)
    leak = LEAK_M_INV_S * spec.dna_fuel_conc_nm * 1e-9
    # Bound the fastest propensity and sample slow T1 even when it times out.
    dt = min(DEADLINE_S / 100, 0.1 / (2 * gain + exchange + leak))
    count = 16 * shots
    x = np.repeat(np.arange(16), shots)
    names = [*INPUTS, *(r.name for r in rails)]
    signals = np.zeros((count, len(names)))
    for bit in range(4):
        high = (x >> bit) & 1
        signals[:, 2 * bit + 1] = 0.1 + 0.8 * high
        signals[:, 2 * bit] = 0.9 - 0.8 * high
    amp = signals[:, len(INPUTS):]
    mix = np.zeros_like(amp)
    reporter = np.zeros((count, len(OUTPUTS)))
    left, right = ([names.index(getattr(r, side)) for r in rails] for side in ("left", "right"))
    out_idx = [names.index(o) - len(INPUTS) for o in OUTPUTS]
    theta = np.array([r.threshold_x for r in rails])
    elapsed = np.full(count, DEADLINE_S)
    decoded = np.full(count, -1)
    terminal = np.zeros_like(reporter)
    events = np.zeros(count)
    fuel_used = np.zeros(count)

    def advance(pool, birth, death, capacity, step):
        drift = (birth - death) * step
        noise = np.sqrt((birth + death) * step / copies) * rng.standard_normal(pool.shape)
        np.clip(pool + drift + noise, 0, capacity, out=pool)

    t = 0.0
    while t < DEADLINE_S:
        step = min(dt, DEADLINE_S - t)
        # Frozen propensities evaluated at the beginning of the CLE step.
        drive = (np.maximum(signals[:, left] - INPUT_SINK_X, 0)
                 + np.maximum(signals[:, right] - INPUT_SINK_X, 0))
        mix_up = (exchange * drive / 2 + leak) * (2 - mix)
        mix_down = exchange * (1 - drive / 2) * mix
        amp_up = (gain * np.maximum(mix - theta, 0) + leak) * (1 - amp)
        amp_down = reverse * amp
        rep_up = exchange * amp[:, out_idx] * (1 - reporter)
        live = decoded < 0
        amplified = (amp_up * fanout).sum(axis=1)
        fuel_used += live * step * amplified * copies
        events += live * step * copies * (mix_up.sum(axis=1) + amplified + rep_up.sum(axis=1))
        advance(mix, mix_up, mix_down, 2, step)
        advance(amp, amp_up, amp_down, 1, step)
        advance(reporter, rep_up, 0, 1, step)
        t += step
        pairs = reporter.reshape(count, 2, 2)
        valid = ((pairs.max(axis=2) >= 0.75) & (pairs.min(axis=2) < 0.25)).all(axis=1)
        ready = live & valid
        bits = pairs[ready, :, 1] >= 0.75
        decoded[ready] = 2 * bits[:, 0] + bits[:, 1]
        elapsed[ready] = t
        terminal[ready] = reporter[ready]
        if not (live & ~ready).any():
            break
    terminal[decoded < 0] = reporter[decoded < 0]
    traces = {}
    for value in range(16):
        group = slice(value * shots, (value + 1) * shots)
        wanted = math.isqrt(value)
        high, low = wanted >> 1, wanted & 1
        r = terminal[group].mean(axis=0)
        # Decode the actual mean reporter trace; an ambiguous pair has no value.
        pair = r.reshape(2, 2)
        resolved = ((pair.max(axis=1) >= 0.75) & (pair.min(axis=1) < 0.25)).all()
        result = int(2 * (r[1] >= 0.75) + (r[3] >= 0.75)) if resolved else None
        traces[value] = dict(
            decoded_sqrt=result, correct=result == wanted, on_min_x=min(r[high], r[2 + low]),
            off_max_x=max(r[1 - high], r[3 - low]), completion_s=float(elapsed[group].mean()),
            failed_shots=int(np.count_nonzero(decoded[group] != wanted)),
            censored_shots=int(np.count_nonzero(decoded[group] < 0)),
        )
    return traces, round(events.sum() / shots), fuel_used.sum() / shots


def simulate_bio_sqrt4(
    threshold: ThresholdId, *, seed: int = 42, ssa_shots: int = 32,
) -> tuple[dict[str, Any], list[OligoRecord]]:
    if not 1 <= ssa_shots <= 200 or not 0 <= seed <= 2_147_483_647:
        raise ValueError("Expected 1..200 stochastic shots and a nonnegative 31-bit seed.")
    rails = _circuit()
    spec = THRESHOLDS[threshold]
    records, stock, fanout, addresses = _library(rails, threshold, seed)
    step_j, step_kt, dg = binding_step_energy_j(TOEHOLD[:spec.dna_toehold_nt], spec.dna_fuel_conc_nm)
    traces, ops, fuel_used = _kinetics(rails, fanout, threshold, seed, ssa_shots, dg, step_kt)
    failures = sum(p["failed_shots"] for p in traces.values())
    censored = sum(p["censored_shots"] for p in traces.values())
    volume_l = DEFAULT_OVERHEAD.bio_assay_volume_ul * 1e-6
    nm_to_sweep_moles = 16 * volume_l * 1e-9
    fuel_loaded = spec.dna_fuel_conc_nm * fanout.sum() * nm_to_sweep_moles * AVOGADRO
    avg_nt = sum(len(seq) * nm for seq, nm in stock.items()) / stock.total()
    levels = build_bio_l1_l2_l3(
        threshold=threshold, operations_count=ops, step_energy_j=step_j, l1_total_energy_j=ops * step_j,
        l1_total_src=f"{ops} ensemble forward exchange, restoration and reporting events * step_energy_j.",
        time_to_solution_s=sum(p["completion_s"] for p in traces.values()), time_prov="simulated",
        time_src=(f"Sum of 16 mean first valid dual-rail read times. {censored}/{16 * ssa_shots} shots "
                  f"right-censored at {DEADLINE_S:g} s; censored durations are observation budgets."),
        error_rate=failures / (16 * ssa_shots), error_prov="simulated",
        error_src=f"{failures} wrong or unresolved CLE trajectories / {16 * ssa_shots} seeded trajectories.",
        total_strand_moles=stock.total() * nm_to_sweep_moles, avg_strand_length_nt=avg_nt,
        fuel_free_energy_j=max(0.0, fuel_loaded - fuel_used) * step_j,
        overhead=assay_overhead(16),
    )
    for level in levels.values():
        level.notes += (
            " One serial truth table in 16 fresh 50 uL assays. Synthetic two-stage rail gates, "
            "fast threshold sinks, constant fuel activity, 3 / M / s leak. Reporter bands 0.75/0.25. "
            "Unit-length gate exchange carries the modeled toehold step energy. "
            "Stocks use concentration-weighted strand lengths. Tm metadata at 50 nM. "
            "Traces show the mean terminal rails; error counts each shot independently."
        )
        if censored:
            # Keep cost through the stopping rule even when a completed solution
            # has no finite observation. The comparators then return indeterminate.
            for metric in (level.time_to_solution_s, level.energy_to_solution_j,
                           level.energy_delay_product_js):
                metric.formula_or_source += (
                    f" Observed budget expenditure: {metric.value:.12g} {metric.unit}. "
                    "Completed-suite quantity unavailable due to right censoring."
                )
                metric.value = None
                metric.provenance = "unmeasured"
    return dict(
        strand_count=len(records), gate_count=2 * len(rails), toehold_nt=spec.dna_toehold_nt,
        fuel_conc_nm=spec.dna_fuel_conc_nm, toehold_dg_kcal_mol=dg, step_energy_kt=step_kt,
        max_crosstalk=max_pairwise_crosstalk(addresses), levels=levels, per_input=traces,
        caveat=DEFAULT_CAVEAT, ruo_notice=RUO_NOTICE,
    ), records
