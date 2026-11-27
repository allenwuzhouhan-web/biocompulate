"""Registered, zero-delay Boolean netlist and a separate native execution benchmark."""
from __future__ import annotations

import math
import time
from typing import Any

from biocompulate.core.accounting import build_silicon_l1_l2_l3
from biocompulate.core.constants import DEFAULT_CAVEAT, RUO_NOTICE, THRESHOLDS, ThresholdId
from biocompulate.core.models import MetricValue

IMPLEMENTED = True

# Topological order. A register is represented by its Q output. The two final
# registers capture the settled logic one rising edge after the input registers.
NODES = ("b3", "b2", "b1", "b0", "or32", "or10", "inv2", "and_lo", "and_hi",
         "or_q0", "reg_q1", "reg_q0")


def _netlist(x: int) -> tuple[int, ...]:
    b3, b2, b1, b0 = x >> 3, (x >> 2) & 1, (x >> 1) & 1, x & 1
    or32 = b3 | b2
    or10 = b1 | b0
    inv2 = 1 ^ b2
    and_lo = or10 & inv2
    and_hi = b3 & b2
    or_q0 = and_lo | and_hi
    return b3, b2, b1, b0, or32, or10, inv2, and_lo, and_hi, or_q0, or32, or_q0


def _host_power(watts: float | None) -> MetricValue:
    if watts is not None and (not math.isfinite(watts) or watts < 0):
        raise ValueError("Supplied package power must be finite and nonnegative.")
    return MetricValue(
        value=watts, unit="W", provenance="unmeasured" if watts is None else "measured_host",
        formula_or_source=("No package power trace supplied." if watts is None
                           else "Mean package power from the caller's host measurement."),
    )


def _package_energy_source(levels, watts: float | None) -> None:
    """Account for the L1 floor and the provenance of the clock used with supplied watts."""
    if watts is None:
        return
    device = levels["L2"]
    duration = device.time_to_solution_s
    floor_j = levels["L1"].energy_to_solution_j.value
    product_j = watts * duration.value
    source = f"max(L1 {floor_j:.12g} J, supplied {watts:g} W * {duration.value:.12g} s)"
    device.energy_to_solution_j.formula_or_source = source
    device.energy_per_op_j.formula_or_source = source + " / operations_count"
    if duration.provenance != "measured_host" or product_j < floor_j:
        for metric in (device.energy_per_op_j, device.energy_to_solution_j,
                       device.energy_delay_product_js):
            metric.provenance = "analytical"


def simulate_silicon_sqrt4(
    threshold: ThresholdId,
    *,
    host_repeats: int = 2000,
    measured_pkg_power_w: float | None = None,
) -> dict[str, Any]:
    if not 1 <= host_repeats <= 50_000:
        raise ValueError("host_repeats must be in [1, 50000].")
    spec = THRESHOLDS[threshold]
    power = _host_power(measured_pkg_power_w)
    previous = _netlist(0)  # Reset Q = 0, with the inverter already settled.
    traces = {}
    total_switches = 0
    for x in range(16):
        state = _netlist(x)
        rising = sum(new > old for old, new in zip(previous, state))
        falling = sum(new < old for old, new in zip(previous, state))
        decoded = 2 * state[-2] + state[-1]
        traces[x] = dict(decoded_sqrt=decoded, correct=decoded == math.isqrt(x),
                         gate_switches=rising + falling, rising=rising, falling=falling)
        total_switches += rising + falling
        previous = state

    start_ns = time.perf_counter_ns()
    for _ in range(host_repeats):
        for x in range(16):
            _netlist(x)
    elapsed_ns = time.perf_counter_ns() - start_ns
    per_eval_s = elapsed_ns * 1e-9 / (16 * host_repeats)
    # Longest data path is OR -> AND -> OR. Assume it meets one nominal period.
    # First edge launches vector 0, edge 17 captures the last vector.
    sweep_s = 17 / (spec.silicon_clock_ghz * 1e9)
    levels = build_silicon_l1_l2_l3(
        threshold=threshold, gate_switches=total_switches, active_gate_count=len(NODES),
        time_to_solution_s=sweep_s, time_prov="analytical",
        time_src="16 registered vectors + 1 pipeline fill/drain cycle, divided by nominal f_clk.",
        error_rate=sum(not row["correct"] for row in traces.values()) / 16,
        error_prov="simulated", error_src="Settled registered outputs disagreeing with isqrt(x) / 16.",
        measured_pkg_power_w=measured_pkg_power_w,
    )
    for level in levels.values():
        level.notes += (
            f" One serial 16-vector sweep, {total_switches} data-node transitions from settled reset. "
            f"Host Python netlist evaluation took {elapsed_ns} ns for {16 * host_repeats} vectors "
            "(perf_counter_ns, measured_host). Internal clock nodes, glitches and soft faults unmodeled."
        )
    _package_energy_source(levels, measured_pkg_power_w)
    return dict(
        gate_count=len(NODES), mean_switches=total_switches / 16, vdd_v=spec.silicon_vdd_v,
        clock_ghz=spec.silicon_clock_ghz, host_wall_time_s=per_eval_s, host_power_w=power,
        host_elapsed_ns=elapsed_ns, levels=levels, per_input=traces, caveat=DEFAULT_CAVEAT, ruo_notice=RUO_NOTICE,
    )
