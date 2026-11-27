"""Deterministic SantaLucia (1998/2004) DNA nearest-neighbor thermodynamics & crosstalk.

Matches BCMT v0.1 (`backend/bcmt/compiler/thermodynamics.py`) with direct conversions
to Joules per binding event and kT units for comparative bio-vs-silicon accounting.
"""
from __future__ import annotations

import math

from biocompulate.core.constants import (
    BOLTZMANN_J_PER_K,
    DNA_MG2_MM,
    DNA_TEMP_C,
    KCAL_MOL_TO_J_PER_MOLECULE,
)

# SantaLucia (1998) unified NN parameters: (dH [kcal/mol], dS [cal/(mol*K)])
NN_PARAMETERS: dict[str, tuple[float, float]] = {
    "AA/TT": (-7.9, -22.2),
    "AT/TA": (-7.2, -20.4),
    "TA/AT": (-7.2, -21.3),
    "CA/GT": (-8.5, -22.7),
    "GT/CA": (-8.4, -22.4),
    "CT/GA": (-7.8, -21.0),
    "GA/CT": (-8.2, -22.2),
    "CG/GC": (-10.6, -27.2),
    "GC/CG": (-9.8, -24.4),
    "GG/CC": (-8.0, -19.9),
}

_COMPLEMENT = str.maketrans("ATCG", "TAGC")
_STEPS: dict[str, tuple[float, float]] = {}
for _pair, _vals in NN_PARAMETERS.items():
    _top = _pair.split("/")[0]
    _STEPS[_top] = _vals
    _STEPS[_top.translate(_COMPLEMENT)[::-1]] = _vals

R_CAL: float = 1.9872


def validate_dna(sequence: str, minimum: int = 1) -> str:
    if not isinstance(sequence, str) or len(sequence) < minimum or (set(sequence) - set("ATCG")):
        raise ValueError(f"Sequence must contain at least {minimum} uppercase ATCG bases")
    return sequence


def reverse_complement(seq_5to3: str) -> str:
    return validate_dna(seq_5to3).translate(_COMPLEMENT)[::-1]


def gc_fraction(seq_5to3: str) -> float:
    seq = validate_dna(seq_5to3)
    return (seq.count("G") + seq.count("C")) / len(seq)


def has_homopolymer(seq_5to3: str, run_length: int = 4) -> bool:
    seq = validate_dna(seq_5to3)
    return any(base * run_length in seq for base in "ATCG")


def _enthalpy_entropy(sequence: str, mg2_mm: float) -> tuple[float, float]:
    seq = validate_dna(sequence, 2)
    if not math.isfinite(mg2_mm) or mg2_mm <= 0:
        raise ValueError("mg2_mm must be finite and positive")
    dh, ds = 0.2, -5.7
    for idx in range(len(seq) - 1):
        h, s = _STEPS[seq[idx : idx + 2]]
        dh += h
        ds += s
    terminal_at = int(seq[0] in "AT") + int(seq[-1] in "AT")
    dh += 2.2 * terminal_at
    ds += 6.9 * terminal_at
    if seq == seq.translate(_COMPLEMENT)[::-1]:
        ds -= 1.4
    # von Ahsen (2001) divalent Mg2+ sodium-equivalent correction
    na_eq_m = 0.120 * math.sqrt(mg2_mm)
    ds += 0.368 * (len(seq) - 1) * math.log(na_eq_m)
    return dh, ds


def duplex_dg_kcal_mol(
    seq_5to3: str,
    temperature_c: float = DNA_TEMP_C,
    mg2_mm: float = DNA_MG2_MM,
) -> float:
    """Standard duplex association free energy ΔG° (kcal/mol; negative = favorable)."""
    if not math.isfinite(temperature_c) or temperature_c <= -273.15:
        raise ValueError("temperature_c must be finite and above absolute zero")
    dh, ds = _enthalpy_entropy(seq_5to3, mg2_mm)
    return dh - (temperature_c + 273.15) * ds / 1000.0


def duplex_tm_c(
    seq_5to3: str,
    strand_conc_nm: float = 50.0,
    mg2_mm: float = DNA_MG2_MM,
) -> float:
    """Melting temperature Tm (°C) at total strand concentration Ct (nM)."""
    if not math.isfinite(strand_conc_nm) or strand_conc_nm <= 0:
        raise ValueError("strand_conc_nm must be finite and positive")
    ct_m = strand_conc_nm * 1e-9
    dh, ds = _enthalpy_entropy(seq_5to3, mg2_mm)
    divisor = 1 if seq_5to3 == reverse_complement(seq_5to3) else 4
    denom = ds + R_CAL * math.log(ct_m / divisor)
    if denom >= 0 or dh >= 0:
        raise ValueError("Conditions outside duplex melting model")
    return dh * 1000.0 / denom - 273.15


def binding_step_energy_j(
    toehold_seq: str,
    fuel_conc_nm: float,
    ref_conc_nm: float = 10.0,
    temperature_c: float = DNA_TEMP_C,
    mg2_mm: float = DNA_MG2_MM,
) -> tuple[float, float, float]:
    """Compute effective single-step DNA strand-displacement free-energy dissipation.

    Returns ``(energy_j, energy_kt, dg_kcal_mol)`` where ``energy_j`` combines the
    SantaLucia toehold hybridization free energy ``|ΔG°|`` and the concentration-driven
    chemical-potential boost ``k_B * T * ln(fuel_conc / ref_conc)`` (non-negative).
    """
    dg_kcal = duplex_dg_kcal_mol(toehold_seq, temperature_c=temperature_c, mg2_mm=mg2_mm)
    t_k = temperature_c + 273.15
    kt_j = BOLTZMANN_J_PER_K * t_k
    base_j = abs(dg_kcal) * KCAL_MOL_TO_J_PER_MOLECULE
    conc_boost_j = kt_j * max(0.0, math.log(max(fuel_conc_nm, 1e-6) / max(ref_conc_nm, 1e-6)))
    total_j = base_j + conc_boost_j
    return total_j, total_j / kt_j, dg_kcal


def toehold_strand_displacement_rate(
    toehold_dg_kcal_mol: float,
    temperature_c: float = DNA_TEMP_C,
) -> float:
    """Empirical Zhang & Winfree (2009, JACS) toehold-mediated strand displacement rate (M^-1 s^-1).

    Saturates near ~3e6 M^-1 s^-1 for strong >=6-nt toeholds and drops exponentially
    for weak <=4-nt toeholds where dissociation competes with branch migration.
    """
    k_max = 3.0e6  # M^-1 s^-1 (Qian & Winfree / Zhang & Winfree 2009)
    # Activation crossover around ΔG° ≈ -7.5 kcal/mol at 23 °C
    t_k = temperature_c + 273.15
    rt_kcal = (R_CAL * t_k) / 1000.0
    dg_half = -7.5
    exponent = max(-40.0, min(40.0, (toehold_dg_kcal_mol - dg_half) / rt_kcal))
    return k_max / (1.0 + math.exp(exponent))


def crosstalk_score(left: str, right: str) -> float:
    """Longest exact reverse-complement substring normalized by max sequence length."""
    l_seq, r_seq = validate_dna(left), validate_dna(right)
    rev = reverse_complement(r_seq)
    for width in range(min(len(l_seq), len(r_seq)), 0, -1):
        if any(l_seq[i : i + width] in rev for i in range(len(l_seq) - width + 1)):
            return width / max(len(l_seq), len(r_seq))
    return 0.0


def max_pairwise_crosstalk(sequences: list[str]) -> float:
    """Maximum off-diagonal reverse-complement crosstalk across a list of domains."""
    if len(sequences) < 2:
        return 0.0
    maximum = 0.0
    for i in range(len(sequences)):
        for j in range(i + 1, len(sequences)):
            score = crosstalk_score(sequences[i], sequences[j])
            if score > maximum:
                maximum = score
    return maximum
