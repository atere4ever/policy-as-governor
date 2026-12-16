"""
scenarios/verify_api_fix.py

Verification harness for the process-isolation fix. Runs the simulation
loop slowly (artificial per-tick delay) so an external, genuinely
separate client process has a real window to poll /status and send
/override — exactly how a real dashboard would connect, over HTTP, to
a different OS process. The fix under test is that the API server
itself now runs INSIDE the simulation's process (via
start_api_server_in_thread), so it actually has access to the live
PolicyLayer/Aggregator instances, unlike the old separate
`uvicorn api_server:app` CLI invocation.
"""

import sys
import os
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from policy.policy_layer import PolicyLayer
from domains.public_health import levers as domain_levers, indicators as domain_indicators
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid
from analytics.telemetry import TelemetryBuffer, Aggregator
from dashboard.api_server import start_api_server_in_thread, update_tick

N_TICKS = 200
TICK_DELAY_S = 0.05  # artificial slowdown, ~10s total, gives a client time to poll

policy = PolicyLayer(domain_levers({}), {"policy_schedule": {}})
grid = Grid(width=20, height=20, transmission_rate=0.45, recovery_rate=0.04, quadrant_size=5)
agents = build_initial_agents(n_agents=150, grid_width=20, grid_height=20, n_seed_infected=5, seed=42)
population = AgentPopulation(agents, seed=42)
buffer = TelemetryBuffer()
aggregator = Aggregator(domain_indicators({}), buffer, interval_ticks=5)

api_thread = start_api_server_in_thread(policy, aggregator, initial_tick=0)
print("[VERIFY] API thread started, beginning slow tick loop...", flush=True)

for tick in range(N_TICKS):
    update_tick(tick)
    grid.refresh_occupancy(population.agents)
    state = policy.get_state(tick)
    events = population.step_all(state, grid)
    for e in events:
        buffer.push(e)
    aggregator.collect(buffer.drain())
    aggregator.maybe_aggregate(tick)
    time.sleep(TICK_DELAY_S)

print("[VERIFY] Tick loop finished.", flush=True)
api_thread.stop()
