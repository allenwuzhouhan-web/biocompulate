"""Core foundation tests for Biocompulate (thermodynamics, safety, PII, accounting, API security)."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from biocompulate.api import app
from biocompulate.core.accounting import (
    CrossLevelComparisonError,
    build_bio_l1_l2_l3,
    build_silicon_l1_l2_l3,
    compare_same_level,
    dna_mass_grams,
    make_level_metrics,
)
from biocompulate.core.constants import LANDAUER_J_PER_BIT_300K, THRESHOLDS
from biocompulate.core.models import OligoRecord
from biocompulate.core.safety import (
    BCMT_BIOSECURITY_CANARY_50NT,
    SafetyViolationError,
    assess_run_safety,
    compute_content_sha256,
    scan_for_pii_or_paths,
    verify_content_sha256,
)
from biocompulate.core.thermodynamics import (
    binding_step_energy_j,
    crosstalk_score,
    duplex_dg_kcal_mol,
    duplex_tm_c,
    toehold_strand_displacement_rate,
)
from biocompulate.sim.interfaces import finalize_and_seal_run


def test_landauer_and_threshold_monotonicity() -> None:
    assert 2.85e-21 < LANDAUER_J_PER_BIT_300K < 2.90e-21
    assert THRESHOLDS["T1"].dna_toehold_nt == 4
    assert THRESHOLDS["T2"].dna_toehold_nt == 6
    assert THRESHOLDS["T3"].dna_toehold_nt == 7
    assert THRESHOLDS["T1"].silicon_nominal_switch_j == pytest.approx(5.0e-17)
    assert THRESHOLDS["T2"].silicon_nominal_switch_j == pytest.approx(1.125e-16)
    assert THRESHOLDS["T3"].silicon_nominal_switch_j == pytest.approx(2.0e-16)


def test_thermodynamics_santalucia_monotonic_across_toeholds() -> None:
    e4, kt4, dg4 = binding_step_energy_j("ACGT", fuel_conc_nm=10.0)
    e6, kt6, dg6 = binding_step_energy_j("ACGTCA", fuel_conc_nm=100.0)
    e7, kt7, dg7 = binding_step_energy_j("ACGTCAG", fuel_conc_nm=1000.0)
    assert dg7 < dg6 < dg4 < 0.0
    assert LANDAUER_J_PER_BIT_300K < e4 < e6 < e7
    assert kt4 < kt6 < kt7
    assert toehold_strand_displacement_rate(dg7) > toehold_strand_displacement_rate(dg4)
    assert duplex_tm_c("ACGTACGTACGTACG") > 23.0
    assert crosstalk_score("ACGTACGT", "ACGTACGT") == pytest.approx(1.0)


def test_safety_blocks_canary_revcomp_length_and_pii() -> None:
    # Safe oligo passes
    safe = [OligoRecord(id="W1", role="SIG", sequence="ACGTCAGTGCAATCGATGCTAGCTA", length_nt=25)]
    rep = assess_run_safety(safe, payload_for_pii_scan={"ok": True, "cpu": "Apple M5 Pro"})
    assert rep.cleared is True
    assert rep.failed_count == 0

    # Canary hard-blocks SF01
    canary = [OligoRecord(id="CANARY", role="SIG", sequence=BCMT_BIOSECURITY_CANARY_50NT, length_nt=50)]
    rep_canary = assess_run_safety(canary, payload_for_pii_scan={"ok": True})
    assert rep_canary.cleared is False
    assert any(c.id == "SF01_SEQUENCE_BIOSECURITY" and c.status == "fail" for c in rep_canary.checks)

    # Oversized >150 nt oligo hard-blocks SF02
    long_seq = "ACGT" * 40  # 160 nt
    rep_long = assess_run_safety(
        [OligoRecord(id="LONG", role="SIG", sequence=long_seq, length_nt=160)],
        payload_for_pii_scan={"ok": True},
    )
    assert rep_long.cleared is False
    assert any(c.id == "SF02_SYNTHESIS_LENGTH_AND_ALPHABET" and c.status == "fail" for c in rep_long.checks)

    # PII / local home path leak hard-blocks SEC01
    leaks = scan_for_pii_or_paths({"path": "/Users/someuser/project", "contact": "dev@example.com"})
    assert len(leaks) == 2
    rep_pii = assess_run_safety(safe, payload_for_pii_scan={"path": "/Users/someuser/work"})
    assert rep_pii.cleared is False
    assert any(c.id == "SEC01_ZERO_PII_AND_PATHS" and c.status == "fail" for c in rep_pii.checks)


def test_accounting_refuses_cross_level_and_sub_landauer() -> None:
    bio = build_bio_l1_l2_l3(
        threshold="T2",
        operations_count=20,
        step_energy_j=5.6e-20,
        l1_total_energy_j=20 * 5.6e-20,
        l1_total_src="20 * 5.6e-20 J",
        time_to_solution_s=600.0,
        time_prov="simulated",
        time_src="ODE",
        error_rate=0.01,
        error_prov="simulated",
        error_src="SSA",
        total_strand_moles=1e-12,
        avg_strand_length_nt=36.0,
        fuel_free_energy_j=1e-9,
    )
    si = build_silicon_l1_l2_l3(
        threshold="T2",
        gate_switches=18,
        time_to_solution_s=1e-8,
        time_prov="analytical",
        time_src="clock_cycles",
        error_rate=0.0,
        error_prov="simulated",
        error_src="exact_netlist",
    )
    # Same-level comparison works
    cmp_l1 = compare_same_level(bio["L1"], si["L1"])
    assert cmp_l1.level == "L1"
    assert cmp_l1.energy_winner in ("bio_dna", "silicon_cmos")

    # Cross-level comparison is strictly forbidden
    with pytest.raises(CrossLevelComparisonError):
        compare_same_level(bio["L1"], si["L2"])

    # Sub-Landauer energy per op is strictly forbidden
    with pytest.raises(ValueError, match="Landauer"):
        make_level_metrics(
            level="L1",
            substrate="bio_dna",
            threshold="T1",
            operations_count=1,
            energy_per_op_j=1.0e-22,
            energy_per_op_prov="analytical",
            energy_per_op_src="invalid",
            time_to_solution_s=1.0,
            time_prov="simulated",
            time_src="test",
            energy_to_solution_j=1.0e-22,
            energy_total_prov="simulated",
            energy_total_src="test",
            error_rate=0.0,
            error_prov="simulated",
            error_src="test",
        )

    assert dna_mass_grams(6.02214076e23, 20.0) == pytest.approx(20.0 * 327.0)


def test_sealed_run_matches_json_schema_and_sha256() -> None:
    run = finalize_and_seal_run(run_id="foundation-smoke", seed=42)
    payload = run.model_dump(mode="json")
    assert verify_content_sha256(payload) is True
    assert compute_content_sha256(payload) == payload["content_sha256"]

    # Tampering invalidates the seal
    tampered = dict(payload)
    tampered["seed"] = 99
    assert verify_content_sha256(tampered) is False

    # Schema validation passes cleanly
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "benchmark_run.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=payload, schema=schema)


def test_api_health_security_headers_and_bounds() -> None:
    client = TestClient(app)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    body = r.json()
    assert body["ok"] is True
    assert "simulators" in body

    r_const = client.get("/api/constants")
    assert r_const.status_code == 200
    assert set(r_const.json()["thresholds"].keys()) == {"T1", "T2", "T3"}

    # DoS bound check: N=30 must be rejected with 422
    r_dos = client.post("/api/run/task2", json={"n_min": 5, "n_max": 30})
    assert r_dos.status_code == 422

    # Path traversal on saved runs must be rejected with 400 or 404
    r_trav = client.get("/api/runs/..%2F..%2Fetc%2Fpasswd")
    assert r_trav.status_code in (400, 404)
