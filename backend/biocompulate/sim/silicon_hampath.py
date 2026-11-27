"""Native permutation backtracking and sparse Held–Karp on identical directed graphs."""
from __future__ import annotations

import math
import time
from typing import Any

from biocompulate.core.accounting import build_silicon_l1_l2_l3
from biocompulate.core.constants import DEFAULT_CAVEAT, RUO_NOTICE, THRESHOLDS, ThresholdId
from biocompulate.sim.bio_hampath import Graph, make_benchmark_graph, negative_control
from biocompulate.sim.silicon_sqrt4 import _host_power, _package_energy_source

IMPLEMENTED = True
SWITCHES_PER_WORK_UNIT = 120  # Gate-equivalent scenario assumption, not a CPU event counter.


def _neighbors(graph: Graph) -> tuple[int, ...]:
    return tuple(sum(1 << v for v in row) for row in graph)


class _BudgetReached(Exception):
    pass


def _backtrack(graph: Graph, control: Graph, step_cap: int, time_cap_s: float):
    """Textbook brute force: enumerate interior permutations, verify edges at leaves.

    Both decisions share the candidate stream. The planted ascending order is
    visited first; a negative decision requires exhausting this baseline. A
    DFS that prunes missing edges in prefixes would explore a smaller tree.
    """
    n = len(graph)
    adj = (_neighbors(graph), _neighbors(control))
    found = [False, False]
    route = [0] * (n - 1) + [n - 1]
    visited = 0

    def visit(remaining: int, depth: int) -> None:
        nonlocal visited
        visited += 1
        if not remaining:
            for i, neighbors in enumerate(adj):
                if not found[i]:
                    found[i] = all(neighbors[u] & (1 << v) for u, v in zip(route, route[1:]))
            return
        choices = remaining
        while choices and not all(found):
            if visited >= step_cap or time.perf_counter_ns() >= deadline_ns:
                raise _BudgetReached
            bit = choices & -choices
            choices ^= bit
            route[depth] = bit.bit_length() - 1
            visit(remaining ^ bit, depth + 1)

    start_ns = time.perf_counter_ns()
    deadline_ns = start_ns + round(time_cap_s * 1e9)
    try:
        visit(((1 << (n - 1)) - 1) ^ 1, 1)
        complete = True
    except _BudgetReached:
        complete = False
    elapsed_ns = time.perf_counter_ns() - start_ns
    unfound = False if complete else None
    decisions = tuple(True if hit else unfound for hit in found)
    return decisions, visited, elapsed_ns, complete


def _held_karp(graph: Graph) -> tuple[bool, int, int]:
    """D[mask] is a bitset of reachable final vertices for that visited subset."""
    n = len(graph)
    neighbors = _neighbors(graph)
    end = 1 << (n - 1)
    frontier = {1: 1}
    states = relaxations = 0
    for length in range(1, n):
        following: dict[int, int] = {}
        for mask, endpoints in frontier.items():
            while endpoints:
                last = endpoints & -endpoints
                endpoints ^= last
                states += 1
                choices = neighbors[last.bit_length() - 1] & ~mask
                if length < n - 1:
                    choices &= ~end
                while choices:
                    bit = choices & -choices
                    choices ^= bit
                    child = mask | bit
                    following[child] = following.get(child, 0) | bit
                    relaxations += 1
        frontier = following
        if not frontier:
            break
    accepted = bool(frontier.get((1 << n) - 1, 0) & end)
    return accepted, states + int(accepted), relaxations


def _solver_levels(threshold, elapsed_ns, observed_work, modeled_work, decisions,
                   complete, measured_pkg_power_w, description):
    # T2 is the unscaled host reference. T1/T3 apply a frequency sensitivity
    # scenario to a fresh host observation. No host clock or voltage is set.
    scale = THRESHOLDS["T2"].silicon_clock_ghz / THRESHOLDS[threshold].silicon_clock_ghz
    seconds = elapsed_ns * 1e-9 * (modeled_work / observed_work) * scale
    time_prov = "measured_host" if complete and scale == 1 else "analytical"
    timing = (f"perf_counter_ns observed {elapsed_ns} ns (measured_host) over {observed_work} work units. "
              f"Reported seconds = observed_ns * 1e-9 * ({modeled_work}/{observed_work}) "
              f"* nominal f_T2/f_setpoint ({scale:.9g}). {description}")
    error = sum(a != b for a, b in zip(decisions, (True, False))) / 2 if complete else None
    levels = build_silicon_l1_l2_l3(
        threshold=threshold, gate_switches=modeled_work * SWITCHES_PER_WORK_UNIT,
        time_to_solution_s=seconds, time_prov=time_prov, time_src=timing,
        error_rate=error, error_prov="simulated" if complete else "unmeasured",
        error_src=("Wrong exact decisions / 2 on the planted graph and isolated-vertex control."
                   if complete else "Budget reached. Error for the unfinished decision pair is unmeasured."),
        measured_pkg_power_w=measured_pkg_power_w,
    )
    _package_energy_source(levels, measured_pkg_power_w)
    levels["L1"].energy_delay_product_js.provenance = "analytical"
    levels["L1"].energy_to_solution_j.provenance = "analytical"
    levels["L1"].energy_to_solution_j.formula_or_source = (
        f"{modeled_work} work units * {SWITCHES_PER_WORK_UNIT} assumed transitions/unit * C_eff * V^2 "
        "+ the core's 16-active-gate leakage proxy * duration."
    )
    for level in levels.values():
        level.notes += (
            f" Workload is one planted/control pair. {description} "
            "Gate-equivalent energy is a scenario estimate. Native timings include Python overhead. "
            "Set points are model assumptions; native host DVFS is unmanaged."
        )
        if not complete:
            for metric in (level.energy_per_op_j, level.energy_to_solution_j, level.energy_delay_product_js):
                metric.provenance = "analytical"
    return levels


def simulate_silicon_hampath(
    threshold: ThresholdId, *, n_min: int = 5, n_max: int = 20, seed: int = 42,
    bf_step_cap: int = 250_000, bf_time_cap_s: float = 0.25,
    measured_pkg_power_w: float | None = None,
) -> dict[int, dict[str, Any]]:
    if not 5 <= n_min <= n_max <= 20:
        raise ValueError("Expected 5 <= n_min <= n_max <= 20.")
    if not 1 <= bf_step_cap <= 2_000_000 or not 0 < bf_time_cap_s <= 5:
        raise ValueError("Expected bounded positive search budgets (<= 2000000 nodes and <= 5 s).")
    _host_power(measured_pkg_power_w)
    by_n = {}
    for n in range(n_min, n_max + 1):
        graph = make_benchmark_graph(n, seed)
        control = negative_control(graph)
        bf_decisions, visited, bf_ns, complete = _backtrack(graph, control, bf_step_cap, bf_time_cap_s)
        # Fixed endpoints leave m interior choices. The negative graph forces
        # exhaustion. Its exact permutation-tree size follows 1 + m*T(m-1).
        m = n - 2
        full_tree = sum(math.perm(m, k) for k in range(m + 1))
        bf_work = visited if complete else full_tree
        bf_detail = (
            f"Permutation DFS, adjacency checked at leaves, ascending planted witness first. "
            f"Visited {visited} nodes, step cap {bf_step_cap}, time cap {bf_time_cap_s:g} s. "
            f"Decisions (planted, control) = {bf_decisions}."
        )
        if not complete:
            bf_detail += (f" Capped. Full tree = sum(P({m},k), k=0..{m}) = {full_tree} nodes. "
                          "Full runtime projects the sampled node rate onto the unvisited tree.")
        bf_levels = _solver_levels(threshold, bf_ns, visited, bf_work, bf_decisions, complete,
                                   measured_pkg_power_w, bf_detail)

        start_ns = time.perf_counter_ns()
        pos, pos_states, pos_edges = _held_karp(graph)
        neg, neg_states, neg_edges = _held_karp(control)
        dp_ns = time.perf_counter_ns() - start_ns
        states = pos_states + neg_states
        dp_work = states + pos_edges + neg_edges
        dp_detail = (f"Sparse Held-Karp evaluated {states} reachable (mask,last) states and "
                     f"{pos_edges + neg_edges} edge relaxations. Decisions (planted, control) = {(pos, neg)}.")
        dp_levels = _solver_levels(threshold, dp_ns, dp_work, dp_work, (pos, neg), True,
                                   measured_pkg_power_w, dp_detail)
        by_n[n] = dict(
            edge_count=sum(map(len, graph)), bf_completed=complete,
            bf_cap_reason=None if complete else "step_or_time_budget_exceeded",
            bf_nodes_visited=visited, bf_elapsed_ns=bf_ns, bf_full_tree_nodes=full_tree,
            bf_decisions=bf_decisions, bf_levels=bf_levels,
            dp_completed=True, dp_states_evaluated=states, dp_elapsed_ns=dp_ns,
            dp_decisions=(pos, neg), dp_levels=dp_levels, caveat=DEFAULT_CAVEAT, ruo_notice=RUO_NOTICE,
        )
    return by_n
