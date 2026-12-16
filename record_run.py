"""Record a real run for the dashboard replay. Place this file in the repo root (next to config/, policy/, ...).
Usage: python record_run.py <seed> <out.jsonl>
Orchestrator loop (same layers as scenarios/run_scenario.py, throttled to 0.1 s/tick) + the real API server thread.
An operator thread uses only the HTTP API: it polls /status and POSTs /override (campaign_intensity=0.8) once the KPI I exceeds 14.
Needs: pip install fastapi uvicorn requests pyyaml"""
import sys, os, json, time, threading, yaml, requests
ROOT=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,ROOT)
from policy.policy_layer import PolicyLayer
from domains.public_health import levers as domain_levers, indicators as domain_indicators
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid
from analytics.telemetry import TelemetryBuffer, Aggregator
from dashboard.api_server import start_api_server_in_thread, update_tick
SEED=int(sys.argv[1]); INTERVAL=5; REF=14.0; VAL=0.8; DELAY=0.1; OUT=sys.argv[2]
cfg=yaml.safe_load(open(f"{ROOT}/config/scenario_1_baseline.yaml"))
cfg["scenario_name"]=f"live_demo_seed{SEED}"; cfg["population"]["seed"]=SEED; cfg["run"]["aggregate_interval"]=INTERVAL
g,p,r=cfg["grid"],cfg["population"],cfg["run"]
policy=PolicyLayer(domain_levers(cfg), cfg)
grid=Grid(g["width"],g["height"],g["transmission_rate"],g["recovery_rate"],g["quadrant_size"])
pop=AgentPopulation(build_initial_agents(p["n_agents"],g["width"],g["height"],p["n_seed_infected"],seed=SEED),seed=SEED)
buf=TelemetryBuffer(); agg=Aggregator(domain_indicators(cfg), buf, interval_ticks=INTERVAL)
th=start_api_server_in_thread(policy,agg,host="127.0.0.1",port=8000,initial_tick=0)
log=open(OUT,"w"); stop=threading.Event(); done_override=[False]; events=[]
def operator():
    last=None; s=requests.Session()
    while not stop.is_set():
        try: j=s.get("http://127.0.0.1:8000/status",timeout=2).json()
        except Exception: time.sleep(0.01); continue
        key=(j["tick"],j["kpis"].get("tick"))
        if key!=last:
            last=key; log.write(json.dumps({"type":"status",**j})+"\n"); log.flush()
        if not done_override[0] and j["kpis"].get("I",0)>REF:
            resp=s.post("http://127.0.0.1:8000/override",json={"campaign_intensity":VAL},timeout=2).json()
            done_override[0]=True; log.write(json.dumps({"type":"override_post","request":{"campaign_intensity":VAL},"response":resp,"saw_kpis":j["kpis"]})+"\n"); log.flush()
        time.sleep(0.01)
time.sleep(1.0); ot=threading.Thread(target=operator,daemon=True); ot.start()
for tick in range(r["n_ticks"]):
    update_tick(tick); grid.refresh_occupancy(pop.agents); state=policy.get_state(tick)
    for e in pop.step_all(state,grid): buf.push(e)
    agg.collect(buf.drain()); agg.maybe_aggregate(tick)
    c=pop.counts(); log.write(json.dumps({"type":"truth","tick":tick,**c,"campaign_intensity":state.campaign_intensity})+"\n")
    time.sleep(DELAY)
time.sleep(0.5); stop.set(); ot.join(2); th.stop(); log.close(); print("done")
