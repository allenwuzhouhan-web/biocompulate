"""Cell-free, analytical Adleman search on seeded graphs (doi:10.1126/science.7973651).

A candidate grows by two competitive arm bindings and one nick ligation per
junction. Endpoint, length and vertex selection accept any Hamiltonian order.
All volumes are hypothetical demand. No manufacturing or assay is performed.
"""
from __future__ import annotations

import math
import random
from typing import Any

import numpy as np

from biocompulate.core.accounting import build_bio_l1_l2_l3, dna_mass_grams
from biocompulate.core.constants import (
    AVOGADRO, DEFAULT_CAVEAT, RUO_NOTICE, DEFAULT_OVERHEAD, DNA_TEMP_K, EARTH_MASS_KG,
    KCAL_MOL_TO_J_PER_MOLECULE, KT_J_DNA, PRACTICAL_BENCH_MASS_G,
    PRACTICAL_BENCH_VOLUME_L, THRESHOLDS, ThresholdId,
)
from biocompulate.core.models import OligoRecord
from biocompulate.core.thermodynamics import (
    NN_PARAMETERS, R_CAL, duplex_dg_kcal_mol, max_pairwise_crosstalk,
    reverse_complement, toehold_strand_displacement_rate,
)
from biocompulate.sim.bio_sqrt4 import assay_overhead, check_library, oligo_record, recognition_domains

IMPLEMENTED = True
Graph = tuple[tuple[int, ...], ...]
RT_KCAL = R_CAL * DNA_TEMP_K / 1000
_COMPLEMENT = str.maketrans("ACGT", "TGCA")

# Empirical (kcal/mol, cal/mol/K) for a single internal mismatch next to a
# Watson-Crick pair. doi:10.1021/bi9825091 and the four preceding mismatch
# studies cited there. Duplex reversal gives the other orientation.
_MISMATCH = {
    "AG/TT": (1.0, 0.9), "AT/TG": (-2.5, -8.3), "CG/GT": (-4.1, -11.7),
    "CT/GG": (-2.8, -8.0), "GG/CT": (3.3, 10.4), "GT/CG": (-4.4, -12.3),
    "TG/AT": (-0.1, -1.7), "TT/AG": (-1.3, -5.3), "AA/TG": (-0.6, -2.3),
    "AG/TA": (-0.7, -2.3), "CA/GG": (-0.7, -2.3), "CG/GA": (-4.0, -13.2),
    "GA/CG": (-0.6, -1.0), "GG/CA": (0.5, 3.2), "TA/AG": (0.7, 0.7),
    "TG/AA": (3.0, 7.4), "AC/TT": (0.7, 0.2), "AT/TC": (-1.2, -6.2),
    "CC/GT": (-0.8, -4.5), "CT/GC": (-1.5, -6.1), "GC/CT": (2.3, 5.4),
    "GT/CC": (5.2, 13.5), "TC/AT": (1.2, 0.7), "TT/AC": (1.0, 0.7),
    "AA/TC": (2.3, 4.6), "AC/TA": (5.3, 14.6), "CA/GC": (1.9, 3.7),
    "CC/GA": (0.6, -0.6), "GA/CC": (5.2, 14.2), "GC/CA": (-0.7, -3.8),
    "TA/AC": (3.4, 8.0), "TC/AA": (7.6, 20.2), "AA/TA": (1.2, 1.7),
    "CA/GA": (-0.9, -4.2), "GA/CA": (-2.9, -9.8), "TA/AA": (4.7, 12.9),
    "AC/TC": (0.0, -4.4), "CC/GC": (-1.5, -7.2), "GC/CC": (3.6, 8.9),
    "TC/AC": (6.1, 16.4), "AG/TG": (-3.1, -9.5), "CG/GG": (-4.9, -15.3),
    "GG/CG": (-6.0, -15.8), "TG/AG": (1.6, 3.6), "AT/TT": (-2.7, -10.8),
    "CT/GT": (-5.0, -15.8), "GT/CT": (-2.2, -8.4), "TT/AT": (0.2, -1.5),
}
_STACK_G = {}
for _key, (_h, _s) in (NN_PARAMETERS | _MISMATCH).items():
    _STACK_G[_key] = _STACK_G[_key[::-1]] = _h - DNA_TEMP_K * _s / 1000

# Protocol assumptions, independent of graph size and set point. Relaxation
# and recovery depend on concentration; instrument timings are scenario inputs.
LIGASE_RATE_S = 1 / 60.0
LIGATION_DWELL_S = 60.0
CAPTURE_RECOVERY = 0.9
SIZE_SELECTION_S = 1800.0
TARGET_COPIES = 10


def make_benchmark_graph(n_nodes: int, seed: int) -> Graph:
    """Induced, nested graph family. G5 has 13 edges; each new vertex adds three."""
    if not 5 <= n_nodes <= 20 or not 0 <= seed <= 2_147_483_647:
        raise ValueError("Expected 5..20 nodes and a nonnegative 31-bit seed.")
    rng = random.Random(seed)
    edges = {(u, u + 1) for u in range(4)}
    extras = [(u, v) for u in range(5) for v in range(5) if u != v and (u, v) not in edges]
    edges.update(rng.sample(extras, 9))
    for v in range(5, n_nodes):
        edges.update(((v - 1, v), (rng.randrange(v - 1), v), (v, rng.randrange(v))))
    return tuple(tuple(sorted(v for src, v in edges if src == u)) for u in range(n_nodes))


def negative_control(graph: Graph) -> Graph:
    """An isolated interior vertex makes any spanning path impossible."""
    isolated = len(graph) // 2
    return tuple(tuple(v for v in row if u != isolated and v != isolated)
                 for u, row in enumerate(graph))


def _arm_dg(actual: str, designed: str, *, tail: bool) -> float:
    """Strongest nick-anchored tract, allowing one internal mismatch.

    Both arguments are written in the vertex orientation. The splint is
    antiparallel to 'designed'. The paired tract must reach the nick and have
    paired ends. Bulges, dangling ends and tandem mismatches are unparameterized.
    """
    if actual == designed:
        return duplex_dg_kcal_mol(actual)
    best = math.inf
    for width in range(2, len(actual) + 1):
        span = slice(-width, None) if tail else slice(width)
        strand, target = actual[span], designed[span]
        mismatch = [i for i, (a, b) in enumerate(zip(strand, target)) if a != b]
        if len(mismatch) > 1:
            break
        if mismatch and mismatch[0] in (0, width - 1):
            continue
        dg = duplex_dg_kcal_mol(strand)
        if mismatch:
            bottom = target.translate(_COMPLEMENT)
            perfect = strand.translate(_COMPLEMENT)
            for i in (mismatch[0] - 1, mismatch[0]):
                key = strand[i:i + 2] + "/"
                dg += _STACK_G[key + bottom[i:i + 2]] - _STACK_G[key + perfect[i:i + 2]]
            if strand == reverse_complement(strand):
                dg -= DNA_TEMP_K * 1.4 / 1000  # Heteroduplex loses the symmetry penalty.
        best = min(best, dg)
    return best  # Infinity signifies no nick-compatible binding state.


def _path_probability(step: np.ndarray) -> float:
    """Sum probabilities of all full-length orders 0 -> ... -> N-1, each vertex once."""
    k = len(step) - 2
    size = 1 << k
    dp = np.zeros((size, k))
    bits = 1 << np.arange(k)
    dp[bits, np.arange(k)] = step[0, 1:-1] / len(step)
    cardinality = np.array([0], dtype=np.uint8)
    for _ in range(k):
        cardinality = np.concatenate((cardinality, cardinality + 1))
    for length in range(2, k + 1):
        masks = np.flatnonzero(cardinality == length)
        for j, bit in enumerate(bits):
            ends = masks[(masks & bit) != 0]
            dp[ends, j] = np.einsum("ij,j->i", dp[ends ^ bit], step[1:-1, j + 1])
    return float(dp[-1] @ step[1:-1, -1])


def _pool(graph: Graph, tail_dg: np.ndarray, head_dg: np.ndarray, species_m: float,
          boost_j: float) -> tuple[np.ndarray, float, float, float]:
    """Transition matrix, probability of the planted product, binding events and J per trial."""
    n = len(graph)
    edges = [(u, v) for u, row in enumerate(graph) for v in row]
    src, dst = np.array(edges).T
    # Rows: an exposed tail chooses a splint, then the splint chooses a head.
    a, b = tail_dg[:n, src], head_dg[:n, dst].T
    tail_weights = species_m * np.exp(-a / RT_KCAL)
    head_weights = species_m * np.exp(-b / RT_KCAL)
    attach = tail_weights / (1 + tail_weights.sum(axis=1, keepdims=True))
    extend = head_weights / (1 + head_weights.sum(axis=1, keepdims=True))
    ligated = -math.expm1(-LIGASE_RATE_S * LIGATION_DWELL_S)
    step = (attach @ extend) * ligated
    planted = 1 / n
    for edge, (u, v) in enumerate(edges):
        if v == u + 1:
            planted *= attach[u, edge] * extend[edge, v] * ligated
    if not all(u + 1 in graph[u] for u in range(n - 1)):
        planted = 0.0

    def event_j(dg):
        return np.where(np.isfinite(dg), np.abs(dg) * KCAL_MOL_TO_J_PER_MOLECULE + boost_j, 0.0)

    # Expected costs include chains that terminate before reaching full length.
    tail_cost = (attach * event_j(a)).sum(axis=1)
    head_cost = (extend * event_j(b)).sum(axis=1)
    growing = np.full(n, 1 / n)
    events = energy = 0.0
    for _ in range(n - 1):
        on_splint = growing @ attach
        extended = on_splint @ extend
        events += on_splint.sum() + extended.sum()
        energy += growing @ tail_cost + on_splint @ head_cost
        growing = extended * ligated
    return step, float(planted), float(events), float(energy)


def _walks(graph: Graph) -> int:
    """Exact number passing endpoint and length selection before the uniqueness filter."""
    counts = [1] + [0] * (len(graph) - 1)
    for _ in range(len(graph) - 1):
        following = [0] * len(graph)
        for u, row in enumerate(graph):
            for v in row:
                following[v] += counts[u]
        counts = following
    return counts[-1]


def simulate_bio_hampath(
    threshold: ThresholdId, *, n_min: int = 5, n_max: int = 20, seed: int = 42,
) -> tuple[dict[int, dict[str, Any]], list[OligoRecord]]:
    if not 5 <= n_min <= n_max <= 20:
        raise ValueError("Expected 5 <= n_min <= n_max <= 20.")
    largest = make_benchmark_graph(n_max, seed)
    domains = recognition_domains(2 * n_max, 10, seed)
    heads, tails = domains[::2], domains[1::2]
    vertices = [h + t for h, t in zip(heads, tails)]
    records = [oligo_record(f"V_{i:02}", "vertex", seq) for i, seq in enumerate(vertices)]
    records.extend(oligo_record(f"E_{u:02}_{v:02}", "edge_splint", reverse_complement(tails[u] + heads[v]))
                   for u, row in enumerate(largest) for v in row)
    check_library(records)
    tail_dg = np.array([[_arm_dg(t, other, tail=True) for other in tails] for t in tails])
    head_dg = np.array([[_arm_dg(h, other, tail=False) for other in heads] for h in heads])
    spec = THRESHOLDS[threshold]
    total_m = spec.dna_fuel_conc_nm * 1e-9
    boost_j = KT_J_DNA * math.log(spec.dna_fuel_conc_nm / 10)
    nt = spec.dna_toehold_nt
    tail_wait = [1 / toehold_strand_displacement_rate(duplex_dg_kcal_mol(t[-nt:])) for t in tails]
    head_wait = [1 / toehold_strand_displacement_rate(duplex_dg_kcal_mol(h[:nt])) for h in heads]

    by_n = {}
    for n in range(n_min, n_max + 1):
        graph = make_benchmark_graph(n, seed)
        control = negative_control(graph)
        edges = sum(map(len, graph))
        control_edges = sum(map(len, control))
        species_m = total_m / (n + edges)
        pos, planted, events_p, joules_p = _pool(graph, tail_dg, head_dg, species_m, boost_j)
        neg, _, events_n, joules_n = _pool(control, tail_dg, head_dg, species_m, boost_j)
        recovery = CAPTURE_RECOVERY ** (n + 2)
        trials = math.ceil(TARGET_COPIES / (planted * recovery))
        # Reserve one copy of each stock per independent trial. The negative
        # tube omits the incident edge splints, at the same per-species activity.
        required = trials * (n + edges)
        paired_strands = required + trials * (n + control_edges)
        mass_g = dna_mass_grams(required, 20.0)
        volume_l = required / (AVOGADRO * total_m)
        p_pos = _path_probability(pos) * recovery
        p_neg = _path_probability(neg) * recovery
        fnr = math.exp(trials * math.log1p(-p_pos))
        fpr = -math.expm1(trials * math.log1p(-p_neg))

        tail_s = sum(tail_wait[:n]) / (n * species_m)
        head_s = sum(head_wait[:n]) / (n * species_m)
        assembly_s = (n - 1) * (tail_s + head_s + LIGATION_DWELL_S)
        capture_s = -math.log1p(-CAPTURE_RECOVERY) * head_s
        one_assay_s = (assembly_s + (n + 2) * capture_s + SIZE_SELECTION_S
                       + DEFAULT_OVERHEAD.bio_readout_window_s)
        count = round(trials * (events_p + events_n))
        total_j = trials * (joules_p + joules_n)
        step_j = total_j / count
        unused = paired_strands - trials * (events_p + events_n)
        levels = build_bio_l1_l2_l3(
            threshold=threshold, operations_count=count, step_energy_j=step_j,
            l1_total_energy_j=total_j,
            l1_total_src="Sum of expected tail and head binding flux * arm energy across both pools * trials.",
            time_to_solution_s=2 * one_assay_s, time_prov="analytical",
            time_src=(f"Two serial assays. Each has {n - 1} extension steps of mean 1/(k_tail*C) + "
                      f"1/(k_head*C) + {LIGATION_DWELL_S:g} s, {n + 2} isothermal affinity captures "
                      f"at 90% recovery, {SIZE_SELECTION_S:g} s size selection and one optical window."),
            error_rate=(fnr + fpr) / 2, error_prov="analytical",
            error_src=(f"Balanced (FNR {fnr:.9g} + FPR {fpr:.9g})/2. Probabilities of zero positive "
                       "hits and >=1 negative hit over independent trials, summed over all Hamiltonian orders."),
            total_strand_moles=paired_strands / AVOGADRO, avg_strand_length_nt=20.0,
            fuel_free_energy_j=unused * boost_j,
            overhead=assay_overhead(2),
        )
        cross = max_pairwise_crosstalk(vertices[:n])
        bench = mass_g > PRACTICAL_BENCH_MASS_G
        earth = mass_g > EARTH_MASS_KG * 1000
        for m in levels.values():
            m.notes += (
                f" Serial planted/isolated-vertex control pair. Single planted tube mass and volume are "
                f"demand projections. {trials} trials/tube = ceil(10 / (P_planted * recovery)), "
                f"P_planted={planted:.9g}, recovery=0.9^({n}+2). Reserve one copy of each of "
                f"{n + edges} species/trial. C_species={species_m:.9g} M. Candidate count is exact "
                f"length-{n} endpoint-selected graph walks including repeats. Vertex crosstalk={cross:.4g}. "
                "Competition uses nick-aligned NN tracts with at most one internal mismatch. Independent "
                "equilibrium arm captures, 60 s ligation at 1/60 per second, ideal length selection. "
                "Time assumes parallel chemistry and fixed bench overhead irrespective of demand. "
                "Batch advisory above 100 mL. Synthetic cell-free ligation model (BSL-1+ scope). "
                f"Above 1 L bench volume: {volume_l > PRACTICAL_BENCH_VOLUME_L}. "
                f"Above 10 L containment ceiling: {volume_l > 10}. Isothermal selection, no PCR."
            )
        levels["L1"].energy_to_solution_j.provenance = "analytical"
        levels["L1"].energy_per_op_j.formula_or_source = (
            "Flux-weighted mean of |dG_arm| + kBT ln(C_total/10 nM) for bound arms; "
            "doi:10.1073/pnas.95.4.1460 and doi:10.1021/bi9825091."
        )
        by_n[n] = dict(
            edge_count=edges, candidate_paths=_walks(graph), required_strands=required,
            dna_mass_g=mass_g, reaction_volume_l=volume_l, exceeds_bench_mass=bench,
            exceeds_earth_mass=earth, exceeds_bench_volume=volume_l > PRACTICAL_BENCH_VOLUME_L,
            exceeds_containment_volume=volume_l > 10, false_positive_rate=fpr, false_negative_rate=fnr,
            trials=trials, expected_planted_copies=trials * planted * recovery,
            max_crosstalk=cross, levels=levels, caveat=DEFAULT_CAVEAT, ruo_notice=RUO_NOTICE,
        )
    return by_n, records
