# Biocompulate Methodology, Physics & Safety Rules

Status: Normative specification for comparative simulation (*"Comparing DNA and Silicon Computing Across Energy, Speed, and Scale"*), inheriting BCMT v0.1 (`bcmt-safety-v0.1`) safety/thermodynamics and Synoch PBO scientific honesty & zero-PII rules.

## 1. Benchmark Tasks

### Task 1: 4-Bit Floor Square Root (`⌊√x⌋`, Sequential Digital Logic)
- Inputs: 4-bit unsigned integer `x ∈ {0, …, 15}` encoded as `(b3, b2, b1, b0)`.
- Outputs: 2-bit floor square root `(q1, q0)` where:
  - `q1 = b3 OR b2`
  - `q0 = ((b1 OR b0) AND (NOT b2)) OR (b3 AND b2)`
- **Bio (DNA) Circuit:** Qian & Winfree (2011, *Science* 332:1196) dual-rail seesaw-gate network (~130 strands, 4-bit input rails + threshold/fuel restoration stages + dual-rail fluorescence reporters).
- **Silicon (CMOS) Circuit:** Gate-level combinational + clocked register netlist implementing the identical Boolean function, counting every rising/falling gate transition across all 16 inputs plus subthreshold static leakage over the clock period, cross-checked against native execution timing on the host CPU.

### Task 2: Hamiltonian Path Search (`N = 5..20`, Parallel Search)
- Deterministic directed graphs `G(N)` with a planted Hamiltonian path `v_0 -> v_1 -> ... -> v_{N-1}` plus controlled distractor edges (and matching negative-control graphs with no Hamiltonian path) so error rates (false positives & false negatives) are measurable.
- **Bio (DNA) Circuit:** Adleman (1994, *Science* 266:1021) combinatorial encoding (`20-nt` vertex oligos + `20-nt` complementary edge splints), hybridization + ligation thermodynamics, error probability from mismatch/off-target binding, and Avogadro-scaled physical strand mass and reaction volume as `N` grows from `5` to `20`.
- **Silicon (CMOS) Circuit:**
  1. **Brute-force DFS/backtracking (`O(N!)`)** — direct algorithmic analogue to Adleman's exhaustive path generation, with a strict per-`N` wall-clock & node-visit cap so large `N` terminates safely and records `completed: false, cap_reason: "step_or_time_budget_exceeded"`.
  2. **Held–Karp Dynamic Programming (`O(N² · 2ᴺ)`)** — exact polynomial-exponential silicon baseline that completes across the full `N = 5..20` sweep.

## 2. Three Driving-Force Set Points (`T1`, `T2`, `T3`)

Reference floor: **Landauer limit** at `T = 300 K`:
$$E_{\text{Landauer}} = k_B T \ln 2 \approx 2.8706 \times 10^{-21}\text{ J/bit}\ (0.693\,k_B T)$$

| Set Point | Bio Toehold | Bio Fuel Conc. | Bio Target Step ΔG | Silicon `V_dd` | Silicon `C_eff` | Silicon `E_sw = C_eff · V_dd²` |
|---|---|---|---|---|---|---|
| **T1 (Low)** | `4 nt` | `10 nM` | `~8 kT` (`~3.5 × 10⁻²⁰ J`) | `0.50 V` (near-threshold) | `0.20 fF` | `5.00 × 10⁻¹⁷ J` |
| **T2 (Medium)** | `6 nt` | `100 nM` | `~14 kT` (`~5.6 × 10⁻²⁰ J`) | `0.75 V` | `0.20 fF` | `1.125 × 10⁻¹⁶ J` |
| **T3 (High)** | `7 nt` | `1,000 nM` (`1 µM`) | `~16 kT` (`~6.6 × 10⁻²⁰ J`) | `1.00 V` | `0.20 fF` | `2.00 × 10⁻¹⁶ J` |

DNA duplex free energies are computed explicitly from SantaLucia (1998, *PNAS* 95:1460) and SantaLucia & Hicks (2004, *Annu. Rev. Biophys.* 33:415) with von Ahsen (2001) `Mg²⁺` salt correction at `23 °C`, `12.5 mM Mg²⁺` (plus concentration chemical-potential term `RT ln(C / C_0)`).

## 3. Three Strictly Non-Mixing System Levels (`L1`, `L2`, `L3`)

Comparisons MUST occur strictly within the same level (`L1↔L1`, `L2↔L2`, `L3↔L3`):

1. **`L1` — Physics (Intrinsic Switching):**
   - **Bio:** Free energy released by strand-displacement / hybridization binding reactions (`|ΔG_step|`). Reports both per-single-operation molecular switching energy (`J/op`) and total active-ensemble switching energy (`J`).
   - **Silicon:** Transistor switching energy `N_switches × C_eff × V_dd²`.
2. **`L2` — Device (Operational Overhead):**
   - **Bio:** `L1` + chemical free energy of excess fuel strands in reaction volume + benchtop isothermal thermal control (`2.0 W × t_sol`, cited estimate) + fluorescence optical reader (`0.5 W × t_read`, cited estimate).
   - **Silicon:** Full package active + memory + clock + leakage power × `t_sol` (real privileged `powermetrics` if captured, otherwise clearly tagged `analytical` / `cited_literature` package model; never disguised as measured).
3. **`L3` — Lifecycle (Embodied Manufacturing):**
   - **Bio:** `L2` + phosphoramidite chemical oligo synthesis embodied energy (`12.0 J / (nmol · nt)` = `~240 kJ / µmol` per 20-nt oligo or `~360 kJ / µmol` per 30-nt oligo, `cited_literature`, single-use strands).
   - **Silicon:** `L2` + CMOS wafer fabrication embodied energy amortized over chip operational lifetime (`~2.0 kWh/cm²`, Gupta et al. 2021 / Bardon et al. 2020, `cited_literature`).

## 4. Five Core Metrics & Provenance Tags

Every result cell reports:
1. `energy_per_op_j` (`J/op`)
2. `time_to_solution_s` (`s`)
3. `energy_to_solution_j` (`J`)
4. `error_rate` (`[0, 1]`)
5. `energy_delay_product_js` (`J·s`)

Each quantity carries one of five provenance tags:
- `simulated` — produced by kinetic ODE/CLE/SSA or gate-level logic simulation
- `measured_host` — measured directly on the host machine (e.g. `perf_counter_ns` runtime or privileged `powermetrics`)
- `analytical` — closed-form physics/thermodynamics/Avogadro equation
- `cited_literature` — published overhead estimate with explicit `citation`
- `unmeasured` — explicitly absent (e.g. wet-lab assay, unprivileged power capture)

## 5. Safety, Biosecurity & Privacy Guardrails

- **Biosecurity (`SF01`–`SF06`):** Pure uppercase `ATCG`, `<= 150 nt` ssDNA, zero regulated pathogen/toxin/phage-promoter/`ColE1`/ORF hits, isothermal `4–65 °C`, mandatory RUO & in-silico caveat.
- **Zero PII (`SEC01`):** Automated recursive scan blocks `/Users/`, `/home/`, emails, and personal identifiers from every sealed artifact.
- **App Hardening (`SEC02`):** Strict Pydantic bounds (`5 <= N <= 20`, bounded Monte Carlo shots, bounded brute-force wall-clock cap), localhost-only CORS, security response headers, `allow_nan=False`, and canonical SHA-256 content seals (`SF09`).
