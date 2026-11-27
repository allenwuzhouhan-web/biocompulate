"""Hardened FastAPI service for Biocompulate (strict localhost CORS, security headers, zero-PII)."""
from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from biocompulate import SCHEMA_VERSION, __version__
from biocompulate.core.constants import (
    CITATIONS,
    DEFAULT_CAVEAT,
    DNA_BUFFER_NAME,
    DNA_MG2_MM,
    DNA_TEMP_C,
    KT_J_300K,
    LANDAUER_J_PER_BIT_300K,
    RUO_NOTICE,
    THRESHOLDS,
)
from biocompulate.core.host_probe import probe_host
from biocompulate.core.models import FullSuiteRequest, Task1Request, Task2Request
from biocompulate.core.safety import SafetyViolationError, verify_content_sha256
from biocompulate.sim import (
    SimulatorNotImplementedError,
    run_full_benchmark,
    run_task1,
    run_task2,
    simulator_readiness,
)
from biocompulate.sim.interfaces import finalize_and_seal_run

RUNS_DIR = (Path(__file__).resolve().parents[2] / "runs").resolve()
_SAFE_RUN_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

app = FastAPI(
    title="Biocompulate Comparative Simulator API",
    version=__version__,
    docs_url="/api/docs",
    redoc_url=None,
)

# Strict localhost-only CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5174",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def _security_headers(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def _strict_json_response(payload: dict[str, Any], status_code: int = 200) -> JSONResponse:
    # Enforce allow_nan=False before returning
    raw = json.dumps(payload, allow_nan=False)
    return JSONResponse(content=json.loads(raw), status_code=status_code)


@app.get("/api/health")
def health() -> JSONResponse:
    return _strict_json_response(
        {
            "ok": True,
            "version": __version__,
            "schema_version": SCHEMA_VERSION,
            "host": probe_host().model_dump(mode="json"),
            "simulators": simulator_readiness(),
            "caveat": DEFAULT_CAVEAT,
            "ruo_notice": RUO_NOTICE,
        }
    )


@app.get("/api/constants")
def constants_endpoint() -> JSONResponse:
    return _strict_json_response(
        {
            "landauer_j_per_bit_300k": LANDAUER_J_PER_BIT_300K,
            "kt_j_300k": KT_J_300K,
            "dna_temp_c": DNA_TEMP_C,
            "mg2_mm": DNA_MG2_MM,
            "buffer": DNA_BUFFER_NAME,
            "thresholds": {k: asdict(v) for k, v in THRESHOLDS.items()},
            "citations": CITATIONS,
            "caveat": DEFAULT_CAVEAT,
            "ruo_notice": RUO_NOTICE,
        }
    )


@app.post("/api/run/task1")
def run_task1_endpoint(req: Task1Request) -> JSONResponse:
    try:
        t1 = run_task1(
            thresholds=req.thresholds,
            seed=req.seed,
            ssa_shots=req.ssa_shots,
            host_repeats=req.host_repeats,
        )
        sealed = finalize_and_seal_run(run_id=f"task1-seed{req.seed}", seed=req.seed, task1=t1)
        return _strict_json_response(sealed.model_dump(mode="json"))
    except SimulatorNotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except SafetyViolationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/run/task2")
def run_task2_endpoint(req: Task2Request) -> JSONResponse:
    try:
        t2 = run_task2(
            thresholds=req.thresholds,
            n_min=req.n_min,
            n_max=req.n_max,
            seed=req.seed,
            bf_step_cap=req.bf_step_cap,
            bf_time_cap_s=req.bf_time_cap_s,
        )
        sealed = finalize_and_seal_run(run_id=f"task2-n{req.n_min}-{req.n_max}-seed{req.seed}", seed=req.seed, task2=t2)
        return _strict_json_response(sealed.model_dump(mode="json"))
    except SimulatorNotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except SafetyViolationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/run/full")
def run_full_endpoint(req: FullSuiteRequest) -> JSONResponse:
    try:
        sealed = run_full_benchmark(
            run_id=f"full-n{req.n_min}-{req.n_max}-seed{req.seed}",
            thresholds=req.thresholds,
            n_min=req.n_min,
            n_max=req.n_max,
            seed=req.seed,
            ssa_shots=req.ssa_shots,
            bf_step_cap=req.bf_step_cap,
            bf_time_cap_s=req.bf_time_cap_s,
        )
        return _strict_json_response(sealed.model_dump(mode="json"))
    except SimulatorNotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except SafetyViolationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/runs")
def list_saved_runs() -> JSONResponse:
    """List verified sealed benchmark runs stored inside biocompulate/runs/."""
    items: list[dict[str, Any]] = []
    if RUNS_DIR.exists():
        for path in sorted(RUNS_DIR.glob("*/benchmark_run.json")):
            slug = path.parent.name
            if not _SAFE_RUN_SLUG_RE.match(slug):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                seal_ok = verify_content_sha256(data)
                items.append(
                    {
                        "slug": slug,
                        "run_id": data.get("run_id", slug),
                        "created_utc": data.get("created_utc"),
                        "has_task1": data.get("task1_sqrt4") is not None,
                        "has_task2": data.get("task2_hampath") is not None,
                        "safety_cleared": bool(data.get("safety", {}).get("cleared", False)),
                        "seal_verified": seal_ok,
                    }
                )
            except (OSError, ValueError):
                continue
    return _strict_json_response({"runs": items})


@app.get("/api/runs/{slug}")
def get_saved_run(slug: str) -> JSONResponse:
    """Read a saved sealed run by sanitized slug (strict path traversal guard)."""
    if not _SAFE_RUN_SLUG_RE.match(slug):
        raise HTTPException(status_code=400, detail="Invalid run slug")
    candidate = (RUNS_DIR / slug / "benchmark_run.json").resolve()
    if RUNS_DIR not in candidate.parents or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Saved run not found")
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Corrupt run JSON") from exc
    if not verify_content_sha256(data):
        raise HTTPException(status_code=422, detail="SHA-256 content seal verification failed")
    return _strict_json_response(data)
