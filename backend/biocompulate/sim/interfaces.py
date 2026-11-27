"""Typed contracts and orchestration helpers shared between Neon's API/CLI and Codex's simulators."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from biocompulate.core.accounting import (
    build_honesty_audit,
    compare_same_level,
    compute_hampath_crossovers,
)
from biocompulate.core.constants import (
    DEFAULT_CAVEAT,
    DNA_MG2_MM,
    DNA_TEMP_C,
    KT_J_300K,
    LANDAUER_J_PER_BIT_300K,
    RUO_NOTICE,
    ThresholdId,
)
from biocompulate.core.host_probe import probe_host
from biocompulate.core.models import (
    BenchmarkRun,
    ConstantsSnapshot,
    HamPathPoint,
    OligoRecord,
    Task1Result,
    Task1ThresholdResult,
    Task2Result,
)
from biocompulate.core.safety import (
    SafetyViolationError,
    assess_run_safety,
    compute_content_sha256,
)


class SimulatorNotImplementedError(NotImplementedError):
    """Raised if one of the 4 simulator kernels has not yet been implemented."""


class BioSqrt4Runner(Protocol):
    def __call__(
        self,
        threshold: ThresholdId,
        *,
        seed: int = 42,
        ssa_shots: int = 32,
    ) -> tuple[dict, list[OligoRecord]]: ...


class SiliconSqrt4Runner(Protocol):
    def __call__(
        self,
        threshold: ThresholdId,
        *,
        host_repeats: int = 2000,
        measured_pkg_power_w: float | None = None,
    ) -> dict: ...


class BioHamPathRunner(Protocol):
    def __call__(
        self,
        threshold: ThresholdId,
        *,
        n_min: int = 5,
        n_max: int = 20,
        seed: int = 42,
    ) -> tuple[dict[int, dict], list[OligoRecord]]: ...


class SiliconHamPathRunner(Protocol):
    def __call__(
        self,
        threshold: ThresholdId,
        *,
        n_min: int = 5,
        n_max: int = 20,
        seed: int = 42,
        bf_step_cap: int = 250_000,
        bf_time_cap_s: float = 0.25,
        measured_pkg_power_w: float | None = None,
    ) -> dict[int, dict]: ...


def assemble_task1_result(
    by_threshold: dict[ThresholdId, Task1ThresholdResult],
    oligos: list[OligoRecord],
    notes: list[str] | None = None,
) -> Task1Result:
    """Ensure every Task 1 threshold entry has verified same-level comparisons."""
    for tid, res in by_threshold.items():
        for level in ("L1", "L2", "L3"):
            res.comparisons[level] = compare_same_level(
                res.bio_levels[level],
                res.silicon_levels[level],
            )
    return Task1Result(
        by_threshold=by_threshold,
        oligos=oligos,
        notes=notes or [],
    )


def assemble_task2_result(
    n_min: int,
    n_max: int,
    by_threshold: dict[ThresholdId, list[HamPathPoint]],
    oligos: list[OligoRecord],
    notes: list[str] | None = None,
) -> Task2Result:
    """Attach crossover and physical mass wall summaries to a Task 2 sweep."""
    crossovers = compute_hampath_crossovers(by_threshold)
    return Task2Result(
        n_min=n_min,
        n_max=n_max,
        by_threshold=by_threshold,
        crossovers=crossovers,
        oligos=oligos,
        notes=notes or [],
    )


def finalize_and_seal_run(
    *,
    run_id: str,
    seed: int,
    task1: Task1Result | None = None,
    task2: Task2Result | None = None,
    created_utc: str | None = None,
) -> BenchmarkRun:
    """Screen biosecurity, scan for PII/paths, build honesty audit, and seal SHA-256."""
    host = probe_host()
    all_oligos: list[OligoRecord] = []
    if task1 is not None:
        all_oligos.extend(task1.oligos)
    if task2 is not None:
        all_oligos.extend(task2.oligos)

    timestamp = created_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    max_n = task2.n_max if task2 is not None else 20

    # Pre-build payload dictionary for zero-PII scanning
    draft_payload = {
        "schema_version": "biocompulate-v0.1",
        "run_id": run_id,
        "created_utc": timestamp,
        "seed": seed,
        "caveat": DEFAULT_CAVEAT,
        "ruo_notice": RUO_NOTICE,
        "host": host.model_dump(mode="json"),
        "constants": {
            "landauer_j_per_bit_300k": LANDAUER_J_PER_BIT_300K,
            "kt_j_300k": KT_J_300K,
            "dna_temp_c": DNA_TEMP_C,
            "mg2_mm": DNA_MG2_MM,
        },
        "task1_sqrt4": task1.model_dump(mode="json") if task1 is not None else None,
        "task2_hampath": task2.model_dump(mode="json") if task2 is not None else None,
    }

    safety = assess_run_safety(
        all_oligos,
        payload_for_pii_scan=draft_payload,
        temperature_c=DNA_TEMP_C,
        mg2_mm=DNA_MG2_MM,
        caveat=DEFAULT_CAVEAT,
        ruo_notice=RUO_NOTICE,
        max_n_nodes=max_n,
    )
    if not safety.cleared:
        failed_ids = [c.id for c in safety.checks if c.status == "fail"]
        raise SafetyViolationError(f"Benchmark run blocked by safety/security checks: {failed_ids}")

    zero_pii_ok = all(c.status != "fail" for c in safety.checks if c.id == "SEC01_ZERO_PII_AND_PATHS")
    honesty = build_honesty_audit(
        task1=task1,
        task2=task2,
        powermetrics_status=host.powermetrics_status,
        zero_pii_verified=zero_pii_ok,
    )

    seal_input = {
        **draft_payload,
        "safety": safety.model_dump(mode="json"),
        "honesty_audit": honesty.model_dump(mode="json"),
    }
    digest = compute_content_sha256(seal_input)

    return BenchmarkRun(
        run_id=run_id,
        created_utc=timestamp,
        seed=seed,
        caveat=DEFAULT_CAVEAT,
        ruo_notice=RUO_NOTICE,
        host=host,
        constants=ConstantsSnapshot(
            landauer_j_per_bit_300k=LANDAUER_J_PER_BIT_300K,
            kt_j_300k=KT_J_300K,
            dna_temp_c=DNA_TEMP_C,
            mg2_mm=DNA_MG2_MM,
        ),
        task1_sqrt4=task1,
        task2_hampath=task2,
        safety=safety,
        honesty_audit=honesty,
        content_sha256=digest,
    )
