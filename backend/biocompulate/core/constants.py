"""Exact physical constants, T1-T3 driving-force set points, and cited L2/L3 parameters.

Every non-fundamental constant declares its source citation and provenance tag so
Article 1 tables never conflate simulated physics with literature overhead estimates.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

ThresholdId = Literal["T1", "T2", "T3"]
SystemLevel = Literal["L1", "L2", "L3"]
SubstrateId = Literal["bio_dna", "silicon_cmos"]
ProvenanceTag = Literal[
    "simulated",
    "measured_host",
    "analytical",
    "cited_literature",
    "unmeasured",
]

# Exact SI 2019 physical constants
BOLTZMANN_J_PER_K: float = 1.380649e-23
AVOGADRO: float = 6.02214076e23
CAL_TO_JOULE: float = 4.184
KCAL_MOL_TO_J_PER_MOLECULE: float = (1000.0 * CAL_TO_JOULE) / AVOGADRO

# Temperature and Landauer reference floor
TEMP_LANDAUER_K: float = 300.0
KT_J_300K: float = BOLTZMANN_J_PER_K * TEMP_LANDAUER_K  # 4.141947e-21 J
LANDAUER_J_PER_BIT_300K: float = KT_J_300K * math.log(2.0)  # ~2.8706e-21 J (0.693 kT)

# BCMT active buffer conditions (locked v0.1 decision: TE/TAE + 12.5 mM Mg2+ at 23 C)
DNA_TEMP_C: float = 23.0
DNA_TEMP_K: float = DNA_TEMP_C + 273.15
KT_J_DNA: float = BOLTZMANN_J_PER_K * DNA_TEMP_K
DNA_MG2_MM: float = 12.5
DNA_BUFFER_NAME: str = "TE + 12.5 mM Mg2+"

# Molecular weight & physical ceilings
DNA_AVG_NT_MASS_G_PER_MOL: float = 327.0  # IUPAC average ssDNA dNMP residue mass
EARTH_MASS_KG: float = 5.9722e24
PRACTICAL_BENCH_MASS_G: float = 1.0  # 1 g of synthesized ssDNA (~10^19 strands)
PRACTICAL_BENCH_VOLUME_L: float = 1.0  # 1 L benchtop reaction ceiling for paper comparison

# Mandatory caveats (Synoch honesty rule + BCMT SF06 RUO boundary)
DEFAULT_CAVEAT: str = (
    "In-silico comparative simulation only. DNA circuits are modeled via SantaLucia "
    "nearest-neighbor thermodynamics, seesaw/Adleman kinetics, and Avogadro stoichiometry "
    "— no wet-lab DNA assay was performed, and any 3D-printed physical module contains no DNA. "
    "L2 device and L3 lifecycle overheads rely on explicitly tagged literature estimates unless "
    "host measurements are directly recorded."
)
RUO_NOTICE: str = (
    "Research Use Only (RUO). Biocompulate models and synthetic DNA sequences are for "
    "comparative computational research only and are not validated for clinical diagnosis, "
    "therapeutic dosing, or in vivo administration."
)


@dataclass(frozen=True)
class ThresholdSpec:
    """Paired driving-force set point for DNA and Silicon (Plan 01 T1-T3)."""

    id: ThresholdId
    label: str
    # Bio (DNA) driving force
    dna_toehold_nt: int
    dna_fuel_conc_nm: float
    dna_std_conc_nm: float
    dna_target_kt: float
    dna_nominal_step_j: float
    # Silicon (CMOS) driving force
    silicon_vdd_v: float
    silicon_c_eff_ff: float
    silicon_clock_ghz: float
    silicon_static_power_per_gate_nw: float
    silicon_nominal_switch_j: float
    # Expected qualitative regime
    notes: str


THRESHOLDS: dict[ThresholdId, ThresholdSpec] = {
    "T1": ThresholdSpec(
        id="T1",
        label="Low (Near-Threshold)",
        dna_toehold_nt=4,
        dna_fuel_conc_nm=10.0,
        dna_std_conc_nm=10.0,
        dna_target_kt=8.0,
        dna_nominal_step_j=3.5e-20,
        silicon_vdd_v=0.50,
        silicon_c_eff_ff=0.20,
        silicon_clock_ghz=0.60,
        silicon_static_power_per_gate_nw=0.12,
        silicon_nominal_switch_j=0.20e-15 * (0.50 ** 2),  # 5.00e-17 J
        notes="Lowest driving energy; slowest kinetics/clock and elevated error/leak sensitivity.",
    ),
    "T2": ThresholdSpec(
        id="T2",
        label="Medium (Nominal)",
        dna_toehold_nt=6,
        dna_fuel_conc_nm=100.0,
        dna_std_conc_nm=50.0,
        dna_target_kt=14.0,
        dna_nominal_step_j=5.6e-20,
        silicon_vdd_v=0.75,
        silicon_c_eff_ff=0.20,
        silicon_clock_ghz=2.40,
        silicon_static_power_per_gate_nw=0.35,
        silicon_nominal_switch_j=0.20e-15 * (0.75 ** 2),  # 1.125e-16 J
        notes="Balanced driving force matching standard 6-nt seesaw toeholds and nominal mobile CMOS.",
    ),
    "T3": ThresholdSpec(
        id="T3",
        label="High (Overdriven)",
        dna_toehold_nt=7,
        dna_fuel_conc_nm=1000.0,
        dna_std_conc_nm=100.0,
        dna_target_kt=16.0,
        dna_nominal_step_j=6.6e-20,
        silicon_vdd_v=1.00,
        silicon_c_eff_ff=0.20,
        silicon_clock_ghz=4.00,
        silicon_static_power_per_gate_nw=1.10,
        silicon_nominal_switch_j=0.20e-15 * (1.00 ** 2),  # 2.00e-16 J
        notes="Fastest kinetics/clock and sharpest digital margin at maximum per-step dissipation.",
    ),
}


@dataclass(frozen=True)
class OverheadModel:
    """Explicitly cited L2 (Device) and L3 (Lifecycle) overhead parameters."""

    # Bio L2: benchtop thermal block + optical fluorescence reader
    bio_assay_volume_ul: float = 50.0
    bio_thermal_control_w: float = 2.0
    bio_fluorescence_reader_w: float = 0.5
    bio_readout_window_s: float = 10.0
    # Bio L3: solid-phase phosphoramidite synthesis embodied energy (reagents + synthesizer)
    bio_synthesis_j_per_nmol_nt: float = 12.0  # ~360 J per nmol of 30-nt oligo (reagent+equipment lifecycle)
    # Silicon L2: analytical SoC package baseline when privileged powermetrics is unmeasured
    silicon_pkg_power_w_at_t2: float = 4.5  # Scaled across T1/T2/T3 by (V/V_t2)^2 * (f/f_t2)
    # Silicon L3: CMOS wafer fabrication embodied energy amortized over useful life
    silicon_die_area_cm2: float = 2.2
    silicon_fab_kwh_per_cm2: float = 2.0  # Gupta et al. (2021) HPCA / Bardon et al. (2020) IEDM
    silicon_lifetime_active_hours: float = 15_000.0  # ~5 yr * 3,000 active h/yr

    @property
    def silicon_embodied_power_w(self) -> float:
        """Amortized fabrication energy expressed as an equivalent power rate (J/s)."""
        total_fab_j = self.silicon_die_area_cm2 * self.silicon_fab_kwh_per_cm2 * 3.6e6
        return total_fab_j / (self.silicon_lifetime_active_hours * 3600.0)


DEFAULT_OVERHEAD = OverheadModel()

CITATIONS: dict[str, str] = {
    "landauer": "Landauer, R. (1961), IBM J. Res. Dev. 5(3):183-191; k_B*T*ln(2) at 300 K.",
    "santalucia": "SantaLucia, J. (1998), PNAS 95(4):1460-1465; SantaLucia & Hicks (2004), Annu. Rev. Biophys. 33:415-440.",
    "von_ahsen": "von Ahsen, N. et al. (2001), Clin. Chem. 47(11):1956-1961 (Mg2+ Na-equivalent approximation).",
    "qian_winfree": "Qian, L. & Winfree, E. (2011), Science 332(6034):1196-1201 (Scaling up digital circuit computation with DNA strand displacement cascades).",
    "adleman": "Adleman, L. M. (1994), Science 266(5187):1021-1024 (Molecular computation of solutions to combinatorial problems).",
    "cmos_switch": "Horowitz, M. (2014), IEEE ISSCC Dig. Tech. Papers pp. 10-14 (Computing's energy problem; effective gate switching energy C_eff*V^2).",
    "wafer_embodied": "Gupta, U. et al. (2021), IEEE HPCA / Bardon, M. G. et al. (2020), IEEE IEDM (~2.0 kWh/cm^2 advanced-node wafer fab energy).",
    "oligo_synthesis": "Order-of-magnitude lifecycle estimate for phosphoramidite solid-phase oligo synthesis (reagent + instrument embodied energy); wet-lab energy audit unmeasured.",
    "bio_l2_bench": "Estimated benchtop Peltier isothermal block (2.0 W) and LED/photodiode fluorescence reader (0.5 W); specific instrument power unmeasured.",
}
