"""API contract: status, override (valid/invalid), audit events, local-only default binding.
Starts the real server in a thread on port 8765.  Run:  python tests/test_api.py"""
import inspect, os, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import requests
from policy.policy_layer import PolicyLayer
from analytics.telemetry import TelemetryBuffer, Aggregator
from dashboard import api_server
res = []
B = "http://127.0.0.1:8765"


def check(name, ok, detail=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok and detail else ""))


check("default bind address is 127.0.0.1 (server thread)", inspect.signature(api_server._ServerThread.__init__).parameters["host"].default == "127.0.0.1")
check("default bind address is 127.0.0.1 (start function)", inspect.signature(api_server.start_api_server_in_thread).parameters["host"].default == "127.0.0.1")

policy = PolicyLayer({"policy_schedule": {}}); agg = Aggregator(TelemetryBuffer(), interval_ticks=5)
th = api_server.start_api_server_in_thread(policy, agg, host="127.0.0.1", port=8765)
for _ in range(50):
    try: requests.get(B + "/health", timeout=1); break
    except Exception: time.sleep(0.1)
try:
    for t in range(31):
        api_server.update_tick(t); policy.get_state(t)
    s = requests.get(B + "/status").json()
    check("/status has kpis, policy, tick", set(s) >= {"kpis", "policy", "tick"} and s["tick"] == 30)
    for _ in range(20): requests.get(B + "/status")
    check("polling /status records no audit events", requests.get(B + "/events").json()["events"] == [])

    for bad in ({"campaign_intensity": 5}, {"campaign_intensity": -0.1}, {"resource_multiplier": -1}, {"campaign_intensity": "abc"}):
        r = requests.post(B + "/override", json=bad)
        check(f"rejects {bad} with 422", r.status_code == 422, str(r.status_code))
    check("rejected requests change nothing", requests.get(B + "/events").json()["events"] == [] and policy.peek_state(30).campaign_intensity == 0.0)

    r = requests.post(B + "/override", json={"campaign_intensity": 0.8})
    j = r.json()
    check("valid override accepted", r.status_code == 200 and j["status"] == "success", str(j))
    check("response carries issued_during_tick = 30 and an override_id", j.get("issued_during_tick") == 30 and j.get("override_id") == 1, str(j))
    check("/status shows the pending value without applying it", requests.get(B + "/status").json()["policy"]["campaign_intensity"] == 0.8 and policy.transitions()[0]["applied_at_tick"] is None)
    api_server.update_tick(31); policy.get_state(31)
    tr = requests.get(B + "/events").json()["transitions"]
    check("/events: issued during 30, applied at 31, previous 0.0", tr and tr[0]["issued_during_tick"] == 30 and tr[0]["applied_at_tick"] == 31 and tr[0]["previous_in_force"] == {"campaign_intensity": 0.0}, str(tr))
    r = requests.post(B + "/override", json={"closed_quadrants": ["1,1", "[1, 2]"]})
    check("closed_quadrants accepted in both formats", r.status_code == 200, r.text)
    r = requests.post(B + "/override", json={"closed_quadrants": ["nonsense"]})
    check("bad quadrant rejected with 422", r.status_code == 422, str(r.status_code))
finally:
    th.stop()
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
