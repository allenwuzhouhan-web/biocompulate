"""Independent truth-table, graph, physical-accounting and publication checks."""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import math
import random
from types import SimpleNamespace

import jsonschema
import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient

from biocompulate import api
from biocompulate.core.accounting import CrossLevelComparisonError, compare_same_level
from biocompulate.core.constants import (
    AVOGADRO, DNA_TEMP_K, EARTH_MASS_KG, LANDAUER_J_PER_BIT_300K, THRESHOLDS,
)
from biocompulate.core.models import BenchmarkRun, OligoRecord
from biocompulate.core.safety import (
    SafetyViolationError, scan_for_pii_or_paths, screen_oligos, verify_content_sha256,
)
from biocompulate.core.thermodynamics import duplex_dg_kcal_mol, has_homopolymer, reverse_complement
from biocompulate.sim import bio_hampath as bh
from biocompulate.sim import bio_sqrt4 as bs
from biocompulate.sim import run_full_benchmark, simulator_readiness
from biocompulate.sim import silicon_hampath as sh
from biocompulate.sim import silicon_sqrt4 as ss
from scripts.run_paper_suite import METRICS, ROOT, RUN_JSON, T1_TABLE, T2_TABLE, write_paper_suite


def test_kernels_and_nested_graphs():
    assert simulator_readiness() == dict(bio_sqrt4=True, silicon_sqrt4=True,
                                         bio_hampath=True, silicon_hampath=True)
    largest = bh.make_benchmark_graph(20, 42)
    assert largest != bh.make_benchmark_graph(20, 43)
    for n in range(5, 21):
        graph = bh.make_benchmark_graph(n, 42)
        assert graph == tuple(tuple(v for v in row if v < n) for row in largest[:n])
        assert all(u + 1 in graph[u] for u in range(n - 1))
        assert all(u not in row and len(set(row)) == len(row) for u, row in enumerate(graph))
        assert 2.5 <= sum(map(len, graph)) / n <= 3.0
        neg = bh.negative_control(graph)
        assert not neg[n // 2] and all(n // 2 not in row for row in neg)


@pytest.mark.parametrize("tid", ("T1", "T2", "T3"))
def test_exact_registered_cmos(tid):
    out = ss.simulate_silicon_sqrt4(tid, host_repeats=101)
    rows = out["per_input"]
    # Settled reset, six combinational outputs, four input Qs and two output Qs.
    counts = [0, 5, 2, 1, 10, 2, 2, 1, 6, 5, 2, 1, 7, 2, 2, 1]
    assert [r["gate_switches"] for r in rows.values()] == counts
    for x, row in rows.items():
        assert row["correct"] and row["decoded_sqrt"] == math.isqrt(x)
        assert row["rising"] + row["falling"] == row["gate_switches"]
    spec = THRESHOLDS[tid]
    l1 = out["levels"]["L1"]
    assert l1.operations_count == sum(counts) == 49
    assert out["mean_switches"] == sum(counts) / 16
    assert out["host_wall_time_s"] == out["host_elapsed_ns"] * 1e-9 / (16 * 101) > 0
    assert out["host_power_w"].value is None and out["host_power_w"].provenance == "unmeasured"
    delay = 17 / (spec.silicon_clock_ghz * 1e9)
    dynamic = sum(counts) * 0.2e-15 * out["vdd_v"] ** 2
    leakage = out["gate_count"] * spec.silicon_static_power_per_gate_nw * 1e-9 * delay
    assert l1.energy_to_solution_j.value == pytest.approx(dynamic + leakage, rel=1e-12, abs=0)
    supplied = ss.simulate_silicon_sqrt4(tid, host_repeats=1, measured_pkg_power_w=3.25)
    assert supplied["host_power_w"].provenance == "measured_host"
    assert supplied["host_power_w"].value == 3.25
    assert supplied["levels"]["L2"].energy_to_solution_j.provenance == "analytical"


def test_cle_rails_coverage_and_deadlines():
    outputs = {}
    all_ids = set()
    for tid in THRESHOLDS:
        out, strands = bs.simulate_bio_sqrt4(tid, seed=42, ssa_shots=4)
        outputs[tid] = out
        assert 115 <= out["strand_count"] == len({r.sequence for r in strands}) == len(strands) <= 145
        assert all_ids.isdisjoint(r.id for r in strands)
        all_ids.update(r.id for r in strands)
        assert all(c.status == "pass" for c in screen_oligos(strands))
        assert not any(has_homopolymer(r.sequence) for r in strands)
        assert out["toehold_nt"] == THRESHOLDS[tid].dna_toehold_nt
        assert out["fuel_conc_nm"] == THRESHOLDS[tid].dna_fuel_conc_nm
        assert set(out["per_input"]) == set(range(16))
        assert out["levels"]["L1"].error_rate.value == sum(
            r["failed_shots"] for r in out["per_input"].values()) / 64
    weak = outputs["T1"]
    assert all(r["decoded_sqrt"] is None and r["censored_shots"] == 4 for r in weak["per_input"].values())
    assert weak["levels"]["L1"].time_to_solution_s.value is None
    for tid in ("T2", "T3"):
        strong = outputs[tid]
        assert strong["levels"]["L1"].error_rate.value < weak["levels"]["L1"].error_rate.value
        for x, r in strong["per_input"].items():
            assert r["decoded_sqrt"] == math.isqrt(x) and r["correct"]
            assert r["on_min_x"] >= 0.75 and r["off_max_x"] < 0.25
            assert 0 < r["completion_s"] < weak["per_input"][x]["completion_s"] == bs.DEADLINE_S
    repeated, _ = bs.simulate_bio_sqrt4("T2", ssa_shots=4)
    assert repeated["per_input"] == outputs["T2"]["per_input"]
    _, other = bs.simulate_bio_sqrt4("T2", seed=17, ssa_shots=4)
    assert other[0].sequence != bs.simulate_bio_sqrt4("T2", ssa_shots=1)[1][0].sequence


def test_screen_failure_blocks_both_assembled_libraries(monkeypatch):
    checked_sizes = []
    def rejected(oligos):
        checked_sizes.append(len(oligos))
        oversized = OligoRecord(id="length_test", role="test", sequence="ACGT" * 38, length_nt=152)
        return screen_oligos([*oligos, oversized])
    monkeypatch.setattr(bs, "screen_oligos", rejected)
    for kernel in (bs.simulate_bio_sqrt4, bh.simulate_bio_hampath):
        with pytest.raises(SafetyViolationError, match="SF02"):
            kernel("T2")
    assert len(checked_sizes) == 2 and min(checked_sizes) > 20


def test_mismatch_stacks_and_weighted_path_sum():
    # CGC against the complement of CAC has one internal G:T mismatch.
    def dg(h, s):
        return h - DNA_TEMP_K * s / 1000
    corrected = (duplex_dg_kcal_mol("CGC") - dg(-10.6, -27.2) - dg(-9.8, -24.4)
                 + dg(-4.1, -11.7) + dg(-4.4, -12.3))
    assert bh._arm_dg("CGC", "CAC", tail=True) == pytest.approx(corrected)
    assert corrected > bh._arm_dg("CGC", "CGC", tail=True)
    n = 7
    matrix = np.random.default_rng(123).uniform(0.0, 1 / n, (n, n))
    expected = 0.0
    for middle in itertools.permutations(range(1, n - 1)):
        path = (0, *middle, n - 1)
        expected += math.prod(matrix[a, b] for a, b in itertools.pairwise(path)) / n
    assert bh._path_probability(matrix) == pytest.approx(expected, rel=1e-12, abs=0)


@pytest.mark.parametrize("tid", ("T1", "T2", "T3"))
def test_hybridization_material_balance_and_walls(tid):
    sweep, records = bh.simulate_bio_hampath(tid)
    strands = {r.id: r.sequence for r in records}
    assert all(c.status == "pass" for c in screen_oligos(records))
    assert all(len(s) == 20 and not has_homopolymer(s) for s in strands.values())
    for n, r in sweep.items():
        graph = bh.make_benchmark_graph(n, 42)
        for src, row in enumerate(graph):
            for dst in row:
                assert strands[f"E_{src:02}_{dst:02}"] == reverse_complement(
                    strands[f"V_{src:02}"][10:] + strands[f"V_{dst:02}"][:10])
        moles = r["required_strands"] / AVOGADRO
        assert r["dna_mass_g"] == pytest.approx(moles * 20 * 327, rel=2e-15, abs=0)
        assert r["reaction_volume_l"] == pytest.approx(moles / (THRESHOLDS[tid].dna_fuel_conc_nm * 1e-9), rel=2e-15, abs=0)
        assert r["exceeds_bench_mass"] == (r["dna_mass_g"] > 1.0)
        assert r["exceeds_earth_mass"] == (r["dna_mass_g"] > EARTH_MASS_KG * 1000)
        assert r["exceeds_containment_volume"] == (r["reaction_volume_l"] > 10)
        assert r["expected_planted_copies"] >= 10 - 1e-12
        fnr, fpr = r["false_negative_rate"], r["false_positive_rate"]
        assert 0 <= fnr <= 1 and 0 <= fpr <= 1
        assert r["levels"]["L1"].error_rate.value == (fnr + fpr) / 2
    assert not sweep[5]["exceeds_bench_mass"] and sweep[20]["exceeds_bench_mass"]
    assert not sweep[20]["exceeds_earth_mass"]


def _exists(graph):
    n = len(graph)
    for perm in itertools.permutations(range(1, n - 1)):
        if all(v in graph[u] for u, v in itertools.pairwise((0, *perm, n - 1))):
            return True
    return False


def test_solvers_on_unplanted_graphs_and_time_cap(monkeypatch):
    rng = random.Random(312)
    for _ in range(14):
        graph = tuple(tuple(v for v in range(7) if v != u and rng.random() < 0.4) for u in range(7))
        negative = bh.negative_control(graph)
        truth = _exists(graph)
        assert sh._held_karp(graph)[0] == truth
        assert sh._backtrack(graph, negative, 10000, 1.0)[0] == (truth, False)
    clock_ticks = itertools.count(0, 10)
    monkeypatch.setattr(sh, "time", SimpleNamespace(perf_counter_ns=lambda: next(clock_ticks)))
    _, visited, _, completed = sh._backtrack(graph, negative, 2_000_000, 100e-9)
    assert not completed and 1 <= visited <= 11


def test_capped_work_and_measured_native_dp():
    r = sh.simulate_silicon_hampath("T2", n_min=12, n_max=12, bf_step_cap=40, bf_time_cap_s=5)[12]
    assert r["bf_nodes_visited"] == 40 and not r["bf_completed"]
    assert r["bf_cap_reason"] == "step_or_time_budget_exceeded" and r["bf_decisions"] == (True, None)
    tree = sum(math.perm(10, k) for k in range(11))
    for m in r["bf_levels"].values():
        assert m.time_to_solution_s.provenance == m.energy_to_solution_j.provenance == "analytical"
        assert m.time_to_solution_s.value == pytest.approx(r["bf_elapsed_ns"] * 1e-9 * tree / 40)
        assert m.error_rate.value is None
    assert r["dp_completed"] and r["dp_decisions"] == (True, False)
    dp = r["dp_levels"]["L1"]
    assert dp.time_to_solution_s.provenance == "measured_host"
    assert dp.time_to_solution_s.value == r["dp_elapsed_ns"] * 1e-9 > 0

    # Legitimate zero supplied watts still engages the model's physical floor.
    floor = sh.simulate_silicon_hampath("T2", n_min=5, n_max=5, measured_pkg_power_w=0)[5]["dp_levels"]
    assert floor["L2"].energy_to_solution_j.value == floor["L1"].energy_to_solution_j.value
    assert floor["L2"].energy_to_solution_j.provenance == "analytical"


def _check_sealed(data):
    BenchmarkRun.model_validate(data)
    schema = json.loads((ROOT / "schemas/benchmark_run.schema.json").read_text())
    jsonschema.validate(instance=data, schema=schema)
    assert verify_content_sha256(data) and not verify_content_sha256({**data, "seed": 1234})
    assert scan_for_pii_or_paths(data) == []
    assert data["safety"]["cleared"] and data["safety"]["failed_count"] == 0
    checks = {c["id"].split("_")[0]: c["status"] for c in data["safety"]["checks"]}
    assert checks == dict.fromkeys(("SF01", "SF02", "SF04", "SF06", "SF09", "SEC01", "SEC02"), "pass")
    assert "Research Use Only" in data["ruo_notice"] and "no wet-lab" in data["caveat"]
    assert data["honesty_audit"]["zero_pii_verified"]


def _check_levels(levels):
    assert set(levels) == {"L1", "L2", "L3"}
    energies = []
    for level, block in levels.items():
        assert block.level == level
        assert block.energy_per_op_j.value > LANDAUER_J_PER_BIT_300K
        assert block.landauer_ratio == pytest.approx(block.energy_per_op_j.value / LANDAUER_J_PER_BIT_300K)
        for name in METRICS:
            metric = getattr(block, name)
            assert metric.provenance and metric.formula_or_source
            assert (metric.value is None) == (metric.provenance == "unmeasured")
        energy, duration = block.energy_to_solution_j.value, block.time_to_solution_s.value
        if energy is not None and duration is not None:
            assert block.energy_delay_product_js.value == pytest.approx(energy * duration, abs=0)
            energies.append(energy)
    assert energies == sorted(energies)


def test_full_schema_accounting_and_independent_crossovers():
    run = run_full_benchmark(ssa_shots=4, bf_step_cap=1000)
    _check_sealed(run.model_dump(mode="json"))
    assert len(run.task2_hampath.crossovers) == 3 * 3 * 2
    for tid in THRESHOLDS:
        case = run.task1_sqrt4.by_threshold[tid]
        _check_levels(case.bio_levels)
        _check_levels(case.silicon_levels)
        with pytest.raises(CrossLevelComparisonError):
            compare_same_level(case.bio_levels["L1"], case.silicon_levels["L3"])
        points = run.task2_hampath.by_threshold[tid]
        assert [p.n_nodes for p in points] == list(range(5, 21))
        for p in points:
            assert p.silicon_dp_completed and p.silicon_dp_states_evaluated > 0
            for column in (p.bio_levels, p.silicon_bf_levels, p.silicon_dp_levels):
                _check_levels(column)
    for cross in run.task2_hampath.crossovers:
        points = run.task2_hampath.by_threshold[cross.threshold]
        level = cross.level
        for attr, metric in (("crossover_energy_n", "energy_to_solution_j"),
                             ("crossover_time_n", "time_to_solution_s"),
                             ("crossover_edp_n", "energy_delay_product_js")):
            outcomes = []
            for p in points:
                silicon = p.silicon_bf_levels if cross.silicon_algorithm == "brute_force" else p.silicon_dp_levels
                outcomes.append((p.n_nodes, getattr(p.bio_levels[level], metric).value < getattr(silicon[level], metric).value))
            expected_n = None
            if outcomes and outcomes[-1][1]:
                idx = len(outcomes) - 1
                while idx > 0 and outcomes[idx - 1][1]:
                    idx -= 1
                expected_n = outcomes[idx][0]
            assert getattr(cross, attr) == expected_n
        assert cross.dna_bench_mass_wall_n == min(p.n_nodes for p in points if p.bio_exceeds_bench_mass)
        assert cross.dna_earth_mass_wall_n is None


def _pointer(data, pointer):
    for token in pointer.removeprefix("/").split("/"):
        data = data[int(token)] if isinstance(data, list) else data[token]
    return data


def test_publication_csv_lineage_and_saved_endpoint(tmp_path, monkeypatch):
    run = run_full_benchmark(run_id="paper-draft-v1", thresholds=["T2"], n_max=6, ssa_shots=4)
    destination = tmp_path / run.run_id
    write_paper_suite(run, destination)
    write_paper_suite(run, destination)  # Replacing an existing paper release is supported.
    data = json.loads((destination / RUN_JSON).read_text())
    _check_sealed(data)
    source_map = yaml.safe_load((destination / "source_map.yml").read_text())
    assert source_map["content_sha256"] == data["content_sha256"]
    assert not scan_for_pii_or_paths(source_map)
    for claim in source_map["claims"]:
        path = destination / claim["table"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == claim["file_sha256"]
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == claim["rows"] == {T1_TABLE: 6, T2_TABLE: 18}[path.name]
        for row in rows:
            assert set(row) == set(claim["columns"])
            assert row["caveat"] == data["caveat"] and row["content_sha256"] == data["content_sha256"]
            assert not scan_for_pii_or_paths(row)
            for col, source in claim["columns"].items():
                if not row[col] or col in ("level_pointer", "case_pointer", "solver"):
                    continue
                val = _pointer(data, source.format_map(row))
                assert str(val) == row[col]
    monkeypatch.setattr(api, "RUNS_DIR", tmp_path)
    with TestClient(api.app) as client:
        response = client.get("/api/runs/paper-draft-v1")
        assert response.status_code == 200 and response.json() == data
        (destination / RUN_JSON).write_text(json.dumps({**data, "seed": 1234}))
        assert client.get("/api/runs/paper-draft-v1").status_code == 422


@pytest.mark.parametrize(("endpoint", "body", "has_tasks"), [
    ("task1", {"ssa_shots": 4, "host_repeats": 100}, (True, False)),
    ("task2", {"n_min": 5, "n_max": 7, "bf_step_cap": 1000}, (False, True)),
    ("full", {"n_min": 5, "n_max": 6, "ssa_shots": 4}, (True, True)),
])
def test_fastapi_simulator_endpoints(endpoint, body, has_tasks):
    with TestClient(api.app) as client:
        response = client.post("/api/run/" + endpoint, json={"thresholds": ["T2"], **body})
    assert response.status_code == 200
    data = response.json()
    _check_sealed(data)
    assert tuple(data[key] is not None for key in ("task1_sqrt4", "task2_hampath")) == has_tasks
