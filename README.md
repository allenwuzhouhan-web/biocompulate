# Biocompulate

Comparative **biological (DNA) vs. silicon (CMOS)** circuit simulator and benchmark studio supporting the manuscript *"Comparing DNA and Silicon Computing Across Energy, Speed, and Scale"*.

> **Caveat & Research Use Only (RUO):** All DNA circuit results produced by Biocompulate are **in-silico kinetic, thermodynamic, and stoichiometric simulations** — not wet-lab experiments. Silicon L1 switching energies come from gate-level netlist transition counts (`C·V²`), host runtimes are measured directly on the executing CPU, and L2/L3 embodied overheads are explicitly separated and tagged by provenance (`simulated`, `measured_host`, `analytical`, `cited_literature`, or `unmeasured`). Never mix metrics across system boundaries (`L1`, `L2`, `L3`).

## Benchmark Scope

1. **Task 1 — 4-Bit Floor Square Root (`⌊√x⌋`, Sequential Digital Logic — Silicon's Home Turf)**
   - **Bio (DNA):** Qian & Winfree (2011) dual-rail seesaw-gate architecture (~130 strands) simulated across `T1` (`4-nt`, `10 nM`), `T2` (`6-nt`, `100 nM`), and `T3` (`7-nt`, `1 µM`).
   - **Silicon (CMOS):** Equivalent logic gate netlist counting transitions (`C_eff = 0.2 fF`, `0.5 V / 0.75 V / 1.0 V`) plus native host execution timing (and optional privileged `powermetrics` capture; explicitly marked `unmeasured` if not captured).
2. **Task 2 — Hamiltonian Path Search (`N = 5..20`, Parallel Combinatorial Search — DNA's Home Turf)**
   - **Bio (DNA):** Adleman (1994) combinatorial vertex/edge hybridization and ligation model across `N = 5..20`, tracking SantaLucia `ΔG°`, mismatch error rate, and the physical DNA mass/volume wall.
   - **Silicon (CMOS):** Brute-force backtracking (`O(N!)`, bounded safely against CPU DoS) and Held–Karp dynamic programming (`O(N² · 2ᴺ)`) benchmarked across `N = 5..20` to identify the crossover `N*`.

## Structure

- `backend/` — Python 3.12 (`uv`) physics, thermodynamics, biosecurity/security guardrails, L1–L3 accounting, simulators, CLI, and hardened FastAPI service (`http://127.0.0.1:8010`).
- `frontend/` — React + TypeScript + Vite desktop-grade studio (`http://127.0.0.1:5174`) matching the **BCMT Studio** (SnapGene 9 Light + Shapr3D callout) design language.
- `schemas/` — Strict JSON Schema (`additionalProperties: false`) for sealed benchmark artifacts.
- `docs/` — Formal methodology, equations, citations, honesty audit rules, and security policy.
- `runs/` — Sealed, reproducible, zero-PII benchmark outputs (`.json`, `.csv`, `.yml` source maps).

## Quickstart

```bash
# Backend (Python 3.12 via uv)
cd backend
uv sync
uv run pytest -n auto
uv run uvicorn biocompulate.api:app --host 127.0.0.1 --port 8010

# Frontend Studio (BCMT / SnapGene 9 Light aesthetic)
cd frontend
npm install
npm run dev

# Native macOS Desktop App (.app & .dmg)
./desktop/macos/build-macos-app.sh
```
