"""
api_server.py

FastAPI server for the Interactive Dashboard (Dashboard Layer).

Provides endpoints that implement the Adaptive Decision Loop (ADL):
- GET /status:   Observe  — returns current KPIs and policy state
- POST /override: Intervene — injects policy overrides via PolicyLayer

ARCHITECTURAL NOTE:
This layer intentionally contains NO simulation logic (agent behaviour,
environment dynamics, analytics computation). It acts solely as an
adapter between the Dashboard Layer and the Policy Layer, preserving
the separation of concerns defined in Figure 1 of the paper.

The API server is designed to be consumed by the Streamlit dashboard
(app.py) and forwards human operator interventions to the
PolicyLayer.inject_override() interface. No simulation restart or
state reinitialisation is required.

CORRECTION (process-isolation fix): earlier versions of this docstring
instructed users to start the server via a standalone
`uvicorn api_server:app` command in its own terminal. That approach is
broken: `_policy_layer` and `_aggregator` below are plain module-level
globals, and a separately launched `uvicorn` process imports this
module fresh in its OWN memory space. It never observes the
`initialise_api()` call made by the simulation process, so /status and
/override would 503 indefinitely — the runtime-intervention path this
module exists to provide would silently not work. Use
`start_api_server_in_thread()` (bottom of this file) instead, which
runs the server in a background thread of the SAME process as the
simulation, so the globals are genuinely shared.

Usage:
    # From the simulation orchestrator (see scenarios/run_scenario.py):
    #   thread = start_api_server_in_thread(policy, aggregator)
    #   ... run simulation loop ...
    #   thread.stop()
    #
    # In a separate terminal, only the dashboard needs its own process:
    streamlit run dashboard/app.py

Dependencies:
    pip install fastapi uvicorn pydantic
"""

import threading
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uvicorn
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# --- Pydantic Models ---

class OverrideRequest(BaseModel):
    """
    Policy override request from the dashboard.
    Maps directly to PolicyLayer.inject_override() parameters.
    Only provided fields are updated; None values are ignored.

    Quadrant format: strings in either "row,col" or "[row, col]" form.
    Both are accepted and converted internally.
    """
    # Range-checked: out-of-range or non-finite values are rejected with a 422
    # instead of reaching the PolicyState.
    campaign_intensity: Optional[float] = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    closed_quadrants: Optional[List[str]] = None
    resource_multiplier: Optional[float] = Field(default=None, ge=0.0, allow_inf_nan=False)

    class Config:
        json_schema_extra = {
            "example": {
                "campaign_intensity": 0.8,
                "closed_quadrants": ["1,1", "1,2", "2,1", "2,2"],
            }
        }


class StatusResponse(BaseModel):
    """Response for the /status endpoint."""
    kpis: Dict[str, Any]
    policy: Dict[str, Any]
    tick: int


# --- Global State ---
# Set by initialise_api(); never owned by the server.

_policy_layer = None
_aggregator = None
_current_tick = 0


def initialise_api(policy_layer, aggregator, initial_tick: int = 0) -> None:
    """
    Bind the API server to live simulation objects.

    Call this once from the simulation orchestrator before starting
    uvicorn. The server holds references only — it does not own or
    drive the simulation.

    Args:
        policy_layer: The PolicyLayer instance from the simulation
        aggregator:   The Aggregator instance from the simulation
        initial_tick: Starting tick (usually 0)
    """
    global _policy_layer, _aggregator, _current_tick
    _policy_layer = policy_layer
    _aggregator = aggregator
    _current_tick = initial_tick
    logger.info("[API] Initialised with PolicyLayer and Aggregator")


def update_tick(tick: int) -> None:
    """
    Update the current tick from the simulation loop.

    Call this every tick from the orchestrator so /status returns
    the correct tick value.
    """
    global _current_tick
    _current_tick = tick


def _parse_quadrant(q: str) -> List[int]:
    """
    Parse a quadrant string into a [row, col] integer list.

    Accepts both "row,col" and "[row, col]" formats, handling
    the bracket notation that Python's list repr produces when
    quadrants are round-tripped through session state.
    """
    cleaned = q.strip().strip("[]")
    return [int(c.strip()) for c in cleaned.split(",")]


# --- FastAPI App ---

app = FastAPI(
    title="CW2026 Simulation API",
    description=(
        "Interactive Dashboard Backend for Policy Experimentation.\n\n"
        "Implements the Adaptive Decision Loop (ADL):\n"
        "- GET /status:    Observe — retrieve KPIs and policy state\n"
        "- POST /override: Intervene — inject policy overrides\n\n"
        "Architectural note: This layer contains no simulation logic."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Endpoints ---

@app.get("/status", response_model=StatusResponse)
async def get_status():
    """
    Observe: Retrieve current KPIs and policy state.

    KPIs are served from Aggregator.latest_metrics, which is updated
    every interval_ticks by the simulation loop — no re-aggregation
    on each HTTP request.
    """
    if _policy_layer is None or _aggregator is None:
        raise HTTPException(
            status_code=503,
            detail="Simulation not initialised. Call initialise_api() first."
        )

    # peek_state is a pure read: an observer polling /status must not count as
    # the simulation building its snapshot (that is what get_state records).
    # Falls back to get_state for a PolicyLayer without the audit trail.
    _read_state = getattr(_policy_layer, "peek_state", _policy_layer.get_state)
    policy_state = _read_state(_current_tick)
    policy_dict = {
        "tick": policy_state.tick,
        "campaign_intensity": policy_state.campaign_intensity,
        "closed_quadrants": [list(q) for q in policy_state.closed_quadrants],
        "resource_multiplier": policy_state.resource_multiplier,
    }

    # Aggregator.latest_metrics is a property that returns the last
    # computed snapshot — added to Aggregator to support this API.
    kpis = _aggregator.latest_metrics

    logger.debug(f"[API] Status: tick={_current_tick}, I={kpis.get('I', 0)}")
    return {"kpis": kpis, "policy": policy_dict, "tick": _current_tick}


@app.post("/override")
async def apply_override(request: OverrideRequest):
    """
    Intervene: Inject a policy override via the PolicyLayer.

    Accepts quadrant strings in "row,col" or "[row, col]" format.
    The override is applied to the PolicyLayer and consumed by agents
    on the next simulation tick. No simulation restart occurs.
    """
    if _policy_layer is None:
        raise HTTPException(
            status_code=503,
            detail="Simulation not initialised. Call initialise_api() first."
        )

    override_kwargs = request.dict(exclude_unset=True)

    if "closed_quadrants" in override_kwargs:
        raw = override_kwargs["closed_quadrants"]
        if raw:
            try:
                override_kwargs["closed_quadrants"] = [
                    _parse_quadrant(q) for q in raw
                ]
            except (ValueError, AttributeError) as e:
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid quadrant format: {e}. "
                           f"Expected 'row,col' or '[row, col]'."
                )
        else:
            override_kwargs["closed_quadrants"] = []

    logger.info(f"[ADL] inject_override({override_kwargs})")
    event = _policy_layer.inject_override(**override_kwargs)
    event = event if isinstance(event, dict) else {}

    return {
        "status": "success",
        "message": f"Override applied: {override_kwargs}",
        "tick": _current_tick,
        # Tick of the last snapshot the simulation built: the override arrived
        # during that tick and is first seen the tick after. Unlike `tick`
        # (set at the start of the loop iteration) it cannot be off by one.
        "issued_during_tick": event.get("issued_during_tick"),
        "override_id": event.get("override_id"),
    }


@app.get("/events")
async def get_events():
    """
    Audit trail: recorded policy events (overrides issued, the tick of the
    snapshot that first contained each, scheduled changes). Read-only.
    """
    if _policy_layer is None:
        raise HTTPException(
            status_code=503,
            detail="Simulation not initialised. Call initialise_api() first."
        )
    if not hasattr(_policy_layer, "events"):
        raise HTTPException(status_code=501, detail="PolicyLayer has no audit trail.")
    return {"events": _policy_layer.events(), "transitions": _policy_layer.transitions()}


@app.get("/health")
async def health_check():
    """Health check: returns server status and initialisation state."""
    return {
        "status": "healthy",
        "policy_layer_ready": _policy_layer is not None,
        "aggregator_ready": _aggregator is not None,
        "current_tick": _current_tick,
    }


@app.get("/")
async def root():
    """Root endpoint with API documentation links."""
    return {
        "message": "CW2026 Simulation API",
        "docs": "/docs",
        "endpoints": {
            "GET /status":    "Observe current KPIs and policy state",
            "POST /override": "Intervene by injecting policy overrides",
            "GET /events":    "Audit trail of policy events",
            "GET /health":    "Server health check",
        },
        "architecture_note": (
            "This layer contains no simulation logic. "
            "It acts as an adapter between the Dashboard and Policy layers."
        ),
    }


# --- In-process threaded server (the process-isolation fix) ---

class _ServerThread(threading.Thread):
    """
    Runs uvicorn in a background thread of the CALLING process, rather
    than as a standalone `uvicorn api_server:app` CLI invocation in a
    separate process. This is the entire fix: FastAPI's `app` object,
    and the `_policy_layer`/`_aggregator` globals it reads, now live in
    the same interpreter and memory space as the simulation loop that
    set them via initialise_api(). A separately launched uvicorn
    process would import this module fresh and never see that call.
    """

    def __init__(self, fastapi_app: FastAPI, host: str = "127.0.0.1", port: int = 8000):
        super().__init__(daemon=True)
        config = uvicorn.Config(fastapi_app, host=host, port=port, log_level="warning")
        self.server = uvicorn.Server(config)

    def run(self) -> None:
        self.server.run()

    def stop(self) -> None:
        """Signal uvicorn's server loop to exit. Called by the
        orchestrator after the simulation loop finishes."""
        self.server.should_exit = True


def start_api_server_in_thread(
    policy_layer,
    aggregator,
    host: str = "127.0.0.1",   # local only: /override has no authentication
    port: int = 8000,
    initial_tick: int = 0,
) -> _ServerThread:
    """
    Initialise the API's global state AND start serving it, both within
    the calling process. This replaces the old two-step pattern (call
    initialise_api() here, start `uvicorn api_server:app` elsewhere) that
    silently failed to share state across the process boundary.

    Args:
        policy_layer: The live PolicyLayer instance from the simulation.
        aggregator:   The live Aggregator instance from the simulation.
        host, port:   Bind address for the API server.
        initial_tick: Starting tick (usually 0).

    Returns:
        The running _ServerThread. Call .stop() on it when the
        simulation loop finishes, so the port is released cleanly.
    """
    initialise_api(policy_layer, aggregator, initial_tick=initial_tick)
    thread = _ServerThread(app, host=host, port=port)
    thread.start()
    logger.info(
        f"[API] Server thread started at http://{host}:{port} "
        f"(same process as simulation — globals are genuinely shared)"
    )
    return thread


if __name__ == "__main__":
    # A separately started server cannot see the live simulation (see the
    # process-isolation note above), so running this file directly is not supported.
    raise SystemExit(
        "Do not run api_server.py directly: a separate process cannot see the "
        "running simulation.\nStart a scenario with the API instead:\n"
        "  python scenarios/run_scenario.py config/scenario_1_baseline.yaml --api\n"
        "or, for a paced live demo:  python serve_demo.py --wait"
    )
