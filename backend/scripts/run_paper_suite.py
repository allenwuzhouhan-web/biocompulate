"""Rebuild, validate and publish the two paper tables from a single sealed run."""
from __future__ import annotations

import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import jsonschema
import yaml

from biocompulate.cli import cli_audit
from biocompulate.core.models import BenchmarkRun
from biocompulate.core.safety import scan_for_pii_or_paths, verify_content_sha256
from biocompulate.sim import run_full_benchmark

ROOT = Path(__file__).resolve().parents[2]
RUN_ID = "paper-draft-v1"
RUN_JSON = "benchmark_run.json"
T1_TABLE = "task1_sqrt4_metrics.csv"
T2_TABLE = "task2_hampath_metrics.csv"
METRICS = {
    "energy_per_op_j": ("energy_per_op_j", "energy_per_op_prov"),
    "time_to_solution_s": ("time_to_solution_s", "time_prov"),
    "energy_to_solution_j": ("energy_to_solution_j", "energy_total_prov"),
    "error_rate": ("error_rate", "error_prov"),
    "energy_delay_product_js": ("edp_js", "edp_prov"),
}


def _table_rows(data: dict):
    task1, task2 = [], []
    envelope = {k: data[k] for k in ("caveat", "ruo_notice", "content_sha256")}

    def rows_for(case, pointer, group, context):
        for level, metrics in case[group].items():
            row = dict(threshold=case["threshold"], level=level, substrate=metrics["substrate"],
                       **context, ops=metrics["operations_count"], landauer_ratio=metrics["landauer_ratio"])
            for name, (column, prov) in METRICS.items():
                mv = metrics[name]
                row.update({column: mv["value"], prov: mv["provenance"],
                            column + "_unit": mv["unit"], column + "_source": mv["formula_or_source"]})
            row.update(level_pointer=f"{pointer}/{group}/{level}", case_pointer=pointer, **envelope)
            yield row

    for tid, case in data["task1_sqrt4"]["by_threshold"].items():
        path = f"/task1_sqrt4/by_threshold/{tid}"
        for group in ("bio_levels", "silicon_levels"):
            task1.extend(rows_for(case, path, group, {}))
    for tid, points in data["task2_hampath"]["by_threshold"].items():
        for i, case in enumerate(points):
            path = f"/task2_hampath/by_threshold/{tid}/{i}"
            for solver, group in (("bio_dna", "bio_levels"), ("silicon_bf", "silicon_bf_levels"),
                                  ("silicon_dp", "silicon_dp_levels")):
                bio = solver == "bio_dna"
                bf = solver == "silicon_bf"
                context = dict(
                    n_nodes=case["n_nodes"], edge_count=case["edge_count"], solver=solver,
                    completed=None if bio else case[solver + "_completed"],
                    cap_reason=case["silicon_bf_cap_reason"] if bf else None,
                    nodes_visited=case["silicon_bf_nodes_visited"] if bf else None,
                    states_evaluated=case["silicon_dp_states_evaluated"] if solver == "silicon_dp" else None,
                    candidate_paths=case["bio_candidate_paths"] if bio else None,
                    required_strands=case["bio_required_strands"] if bio else None,
                    dna_mass_g=case["bio_dna_mass_g"] if bio else None,
                    dna_volume_l=case["bio_reaction_volume_l"] if bio else None,
                    exceeds_bench_mass=case["bio_exceeds_bench_mass"] if bio else None,
                    exceeds_earth_mass=case["bio_exceeds_earth_mass"] if bio else None,
                )
                task2.extend(rows_for(case, path, group, context))
    return {T1_TABLE: task1, T2_TABLE: task2}


def _source_map(data, tables, stage):
    # Every row supplies its RFC 6901 pointers, so even individual cells can be
    # resolved without assuming that thresholds or graph sizes are in any order.
    common = {
        "threshold": "{case_pointer}/threshold", "level": "{level_pointer}/level",
        "substrate": "{level_pointer}/substrate", "ops": "{level_pointer}/operations_count",
        "landauer_ratio": "{level_pointer}/landauer_ratio",
        "level_pointer": "RFC 6901 pointer to the sealed LevelMetrics object",
        "case_pointer": "RFC 6901 pointer to the enclosing case",
        "caveat": "/caveat", "ruo_notice": "/ruo_notice", "content_sha256": "/content_sha256",
    }
    for name, (col, prov) in METRICS.items():
        pointer = "{level_pointer}/" + name + "/"
        common.update({col: pointer + "value", prov: pointer + "provenance",
                       col + "_unit": pointer + "unit", col + "_source": pointer + "formula_or_source"})
    fields = {
        "n_nodes": "n_nodes", "edge_count": "edge_count",
        "completed": "{solver}_completed", "cap_reason": "silicon_bf_cap_reason",
        "nodes_visited": "silicon_bf_nodes_visited", "states_evaluated": "silicon_dp_states_evaluated",
        "candidate_paths": "bio_candidate_paths", "required_strands": "bio_required_strands",
        "dna_mass_g": "bio_dna_mass_g", "dna_volume_l": "bio_reaction_volume_l",
        "exceeds_bench_mass": "bio_exceeds_bench_mass", "exceeds_earth_mass": "bio_exceeds_earth_mass",
    }
    claims = []
    for filename, rows in tables.items():
        columns = common.copy()
        if filename == T2_TABLE:
            columns.update({col: "{case_pointer}/" + key for col, key in fields.items()})
            columns["solver"] = "bio_levels -> bio_dna, silicon_bf_levels -> silicon_bf, silicon_dp_levels -> silicon_dp"
        if set(columns) != set(rows[0]):
            raise ValueError("A table column has no source mapping.")
        claims.append(dict(
            claim="Registered 16-vector truth table" if filename == T1_TABLE else "Planted and negative-control search pair",
            table=filename, rows=len(rows), source=RUN_JSON, columns=columns,
            file_sha256=hashlib.sha256((stage / filename).read_bytes()).hexdigest(),
        ))
    return dict(
        paper=data["run_id"], status="simulation draft", source=RUN_JSON,
        content_sha256=data["content_sha256"], caveat=data["caveat"], ruo_notice=data["ruo_notice"],
        note=("Each cell resolves against the same canonically sealed JSON. Expand braces using that CSV row. "
              "An empty numeric cell is unavailable or inapplicable. The native solver completion flag "
              "applies only to silicon search. DNA volume and mass are demand for one planted tube."),
        claims=claims, not_measured=data["honesty_audit"]["unmeasured_items"],
        limits=data["honesty_audit"]["disclosed_failures_or_limits"],
        policy_scope={
            "automated_checks": [c["id"] for c in data["safety"]["checks"]],
            "SF03": "Fixed circuit and graph identifiers; no archive payload or amplification role.",
            "SF05": "Purified synthetic, cell-free model. Enzyme-free logic and enzymatic ligation are distinct.",
            "SF07": "Simulation stage only. No manufacturing bill of materials or synthesis authorization.",
            "SF08": "Local numerical simulation and file export. No vendor gateway or order operation.",
        },
        scalar_provenance={
            "circuit counts, rails and transitions": dict(provenance="simulated",
                source="Count unique synthesized sequences, rail stages or settled net transitions. "
                       "For each input, decode mean terminal reporter rails using ON >=0.75 and OFF <0.25."),
            "logic completion and error": dict(provenance="simulated", source="Mean first valid readout time "
                "per input; a deadline is recorded when censored. Wrong and censored shots / all shots."),
            "strand stability and crosstalk": dict(provenance="analytical", source="Nearest-neighbor dG, "
                "Tm at 50 nM and longest off-diagonal reverse-complement tract / domain length."),
            "voltage, clock, toehold length and fuel concentration": dict(provenance="analytical",
                source="Paired scenario inputs in backend/biocompulate/core/constants.py THRESHOLDS."),
            "host wall time and search counters": dict(provenance="measured_host",
                source="perf_counter_ns around native calls. Count DFS nodes entered and DP states evaluated."),
            "candidate paths": dict(provenance="analytical",
                source="Entry (0,N-1) of the adjacency matrix raised to N-1."),
            "strand, mass and volume demand": dict(provenance="analytical",
                source="Ceil(10/P_recovered_planted) pools, each with N+E strands. "
                       "Use N_A = 6.02214076e23/mol, 327 g/mol/nt, 20 nt, and total stock concentration."),
            "Landauer ratio and crossings": dict(provenance="analytical",
                source="Energy per op divided by k_B*300*ln(2); smallest N* with sustained strict within-level win through N_max."),
        },
        methods={
            "sqrt4_dna": "backend/biocompulate/sim/bio_sqrt4.py. Synthetic reduced circuit; doi:10.1126/science.1200520. "
                         "Counts, rail concentrations and terminal trace calls are simulated. The reported maximum "
                         "crosstalk is over distinct recognition domains. OFF/ON input loading is 0.1/0.9 x.",
            "sqrt4_cmos": "backend/biocompulate/sim/silicon_sqrt4.py. Simulated settled data-node transitions, "
                          "analytical C_eff*V^2 and leakage. Host wall time is measured_host seconds per vector.",
            "graph": "backend/biocompulate/sim/bio_hampath.py make_benchmark_graph(n_nodes, seed). Analytical graph size "
                     "and edge count. The negative control removes every edge incident to vertex floor(N/2).",
            "mass": "Analytical single-tube demand. Candidate paths count endpoint-selected length-N graph walks. "
                    "Required strands = (N+E)*ceil(10/P_recovered_planted). Mass_g = strands*20*327/N_A. "
                    "Volume_L = strands/(N_A*C_total_M). Mass walls compare against 1 g and 5.9722e27 g. "
                    "Demand above 10 L is outside the cell-free assay envelope.",
            "error": "Fixed-register competing splint arms use nearest-neighbor match and isolated internal "
                     "mismatch energies. Exact weighted subset sums include every accepted vertex order. "
                     "The reported error is the average of modeled false-positive and false-negative probabilities. "
                     "doi:10.1073/pnas.95.4.1460; doi:10.1021/bi9825091; doi:10.1126/science.7973651.",
            "search": "backend/biocompulate/sim/silicon_hampath.py. Node/state counters record actual native work. "
                      "The permutation baseline checks adjacency at leaves. The planted witness is visited first. "
                      "Its isolated-vertex control forces exhaustion. Capped durations extrapolate the measured "
                      "node rate. Sparse Held-Karp includes only reachable states. Both gate counts use a "
                      "120-switch work-unit proxy. Actual host ns are preserved in each time source.",
            "accounting": "backend/biocompulate/core/accounting.py, core/constants.py, and docs/methodology-and-rules.md. "
                          "Both DNA kernels use the canonical L3 synthesis constant 12.0 J/(nmol nt) "
                          "(~240 kJ/umol per 20-nt oligo, ~360 kJ/umol per 30-nt oligo). "
                          "Bench, package and fabrication overheads are estimates. A missing solution has "
                          "no achieved EDP; budget expenditures are retained in the metric sources.",
            "crossover": "task2_hampath/crossovers gives the smallest N* where Bio stays strictly superior "
                         "to Silicon for all N >= N* within the same threshold, accounting level and solver. "
                         "Null means no sustained crossover (transient small-N advantages are narrated in interpretation). "
                         "A crossing against a capped baseline depends on its analytical projection. "
                         "A volume outside the assay envelope is a theoretical comparison.",
        },
    )


def write_paper_suite(run: BenchmarkRun, destination: Path) -> None:
    data = run.model_dump(mode="json")
    if not data["safety"]["cleared"] or not verify_content_sha256(data) or scan_for_pii_or_paths(data):
        raise ValueError("Publication requires a cleared, sealed, zero-PII run.")
    schema = json.loads((ROOT / "schemas/benchmark_run.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=data, schema=schema)
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination, prefix=".paper-") as temporary:
        stage = Path(temporary)
        (stage / RUN_JSON).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False,
                                                sort_keys=True, indent=2) + "\n", encoding="utf-8")
        tables = _table_rows(data)
        for filename, rows in tables.items():
            with (stage / filename).open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        sources = _source_map(data, tables, stage)
        if scan_for_pii_or_paths(sources):
            raise ValueError("A source map contains a forbidden identifier.")
        (stage / "source_map.yml").write_text(yaml.safe_dump(sources, sort_keys=False, allow_unicode=True),
                                              encoding="utf-8")
        cli_audit(stage / RUN_JSON)
        # Serialize simultaneous publishers. Roll back on an I/O error and
        # commit the sealed JSON last; per-file replacement is atomic to readers.
        names = [*tables, "source_map.yml", RUN_JSON]
        fd = os.open(destination, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            published = []
            try:
                for name in names:
                    target = destination / name
                    if target.exists():
                        os.link(target, stage / (name + ".prior"))
                    os.replace(stage / name, target)
                    published.append(name)
            except OSError:
                for name in reversed(published):
                    prior = stage / (name + ".prior")
                    if prior.exists():
                        os.replace(prior, destination / name)
                    else:
                        (destination / name).unlink()
                raise
        finally:
            os.close(fd)


def main() -> None:
    run = run_full_benchmark(run_id=RUN_ID, n_min=5, n_max=20, seed=42)
    write_paper_suite(run, ROOT / "runs" / RUN_ID)
    print(f"Published {RUN_ID} with {run.content_sha256}")


if __name__ == "__main__":
    main()
