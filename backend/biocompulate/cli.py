"""Command-line interface for running, auditing, and exporting Biocompulate benchmarks."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Optional

import typer

from biocompulate.core.safety import scan_for_pii_or_paths, verify_content_sha256
from biocompulate.sim import run_full_benchmark, run_task1, run_task2
from biocompulate.sim.interfaces import finalize_and_seal_run

app = typer.Typer(help="Biocompulate: Bio vs. Silicon comparative simulator & honesty auditor.")


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    path.write_text(text, encoding="utf-8")


@app.command("run-task1")
def cli_run_task1(
    output: Path = typer.Option(Path("../runs/task1/benchmark_run.json"), "--output", "-o"),
    seed: int = typer.Option(42, "--seed"),
    ssa_shots: int = typer.Option(32, "--ssa-shots"),
) -> None:
    t1 = run_task1(seed=seed, ssa_shots=ssa_shots)
    sealed = finalize_and_seal_run(run_id=f"task1-seed{seed}", seed=seed, task1=t1)
    _write_json(output, sealed.model_dump(mode="json"))
    typer.echo(f"Sealed Task 1 run -> {output.name} ({sealed.content_sha256})")


@app.command("run-task2")
def cli_run_task2(
    output: Path = typer.Option(Path("../runs/task2/benchmark_run.json"), "--output", "-o"),
    n_min: int = typer.Option(5, "--n-min"),
    n_max: int = typer.Option(20, "--n-max"),
    seed: int = typer.Option(42, "--seed"),
) -> None:
    t2 = run_task2(n_min=n_min, n_max=n_max, seed=seed)
    sealed = finalize_and_seal_run(run_id=f"task2-n{n_min}-{n_max}-seed{seed}", seed=seed, task2=t2)
    _write_json(output, sealed.model_dump(mode="json"))
    typer.echo(f"Sealed Task 2 run -> {output.name} ({sealed.content_sha256})")


@app.command("run-all")
def cli_run_all(
    output: Path = typer.Option(Path("../runs/paper-draft-v1/benchmark_run.json"), "--output", "-o"),
    n_min: int = typer.Option(5, "--n-min"),
    n_max: int = typer.Option(20, "--n-max"),
    seed: int = typer.Option(42, "--seed"),
    ssa_shots: int = typer.Option(32, "--ssa-shots"),
) -> None:
    sealed = run_full_benchmark(
        run_id=output.parent.name or "paper-draft-v1",
        n_min=n_min,
        n_max=n_max,
        seed=seed,
        ssa_shots=ssa_shots,
    )
    _write_json(output, sealed.model_dump(mode="json"))
    typer.echo(f"Sealed full benchmark -> {output.name} ({sealed.content_sha256})")


@app.command("audit")
def cli_audit(path: Path = typer.Argument(..., help="Path to a sealed benchmark_run.json")) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    seal_ok = verify_content_sha256(data)
    pii_hits = scan_for_pii_or_paths(data)
    safety = data.get("safety", {})
    cleared = bool(safety.get("cleared", False))
    typer.echo(f"SHA-256 seal verified : {'PASS' if seal_ok else 'FAIL'}")
    typer.echo(f"Zero-PII / path guard : {'PASS' if not pii_hits else f'FAIL ({len(pii_hits)} hits)'}")
    typer.echo(f"Biosecurity & safety  : {'CLEARED' if cleared else 'BLOCKED'} ({safety.get('passed_count', 0)} pass, {safety.get('warn_count', 0)} warn, {safety.get('failed_count', 0)} fail)")
    if not (seal_ok and not pii_hits and cleared):
        raise typer.Exit(code=1)


@app.command("export-csv")
def cli_export_csv(
    run_json: Path = typer.Argument(..., help="Path to sealed benchmark_run.json"),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir"),
) -> None:
    data = json.loads(run_json.read_text(encoding="utf-8"))
    if not verify_content_sha256(data):
        typer.echo("Refusing export: SHA-256 seal failed.", err=True)
        raise typer.Exit(code=1)
    target = out_dir or run_json.parent
    target.mkdir(parents=True, exist_ok=True)

    t1 = data.get("task1_sqrt4")
    if t1:
        t1_csv = target / "task1_sqrt4_metrics.csv"
        with t1_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([
                "threshold", "level", "substrate", "ops",
                "energy_per_op_j", "energy_per_op_prov",
                "time_to_solution_s", "time_prov",
                "energy_to_solution_j", "energy_total_prov",
                "error_rate", "edp_js", "landauer_ratio",
            ])
            for tid, block in t1["by_threshold"].items():
                for sub_key in ("bio_levels", "silicon_levels"):
                    for lvl in ("L1", "L2", "L3"):
                        m = block[sub_key][lvl]
                        w.writerow([
                            tid, lvl, m["substrate"], m["operations_count"],
                            m["energy_per_op_j"]["value"], m["energy_per_op_j"]["provenance"],
                            m["time_to_solution_s"]["value"], m["time_to_solution_s"]["provenance"],
                            m["energy_to_solution_j"]["value"], m["energy_to_solution_j"]["provenance"],
                            m["error_rate"]["value"], m["energy_delay_product_js"]["value"], m["landauer_ratio"],
                        ])
        typer.echo(f"Wrote {t1_csv.name}")

    t2 = data.get("task2_hampath")
    if t2:
        t2_csv = target / "task2_hampath_metrics.csv"
        with t2_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([
                "threshold", "n_nodes", "edge_count", "level", "solver",
                "completed", "energy_per_op_j", "time_to_solution_s",
                "energy_to_solution_j", "error_rate", "edp_js",
                "dna_mass_g", "dna_volume_l",
            ])
            for tid, points in t2["by_threshold"].items():
                for p in points:
                    for lvl in ("L1", "L2", "L3"):
                        for solver_name, key, comp in (
                            ("bio_dna", "bio_levels", True),
                            ("silicon_bf", "silicon_bf_levels", p["silicon_bf_completed"]),
                            ("silicon_dp", "silicon_dp_levels", p["silicon_dp_completed"]),
                        ):
                            m = p[key][lvl]
                            w.writerow([
                                tid, p["n_nodes"], p["edge_count"], lvl, solver_name, comp,
                                m["energy_per_op_j"]["value"], m["time_to_solution_s"]["value"],
                                m["energy_to_solution_j"]["value"], m["error_rate"]["value"],
                                m["energy_delay_product_js"]["value"],
                                p["bio_dna_mass_g"] if solver_name == "bio_dna" else "",
                                p["bio_reaction_volume_l"] if solver_name == "bio_dna" else "",
                            ])
        typer.echo(f"Wrote {t2_csv.name}")


if __name__ == "__main__":
    app()
