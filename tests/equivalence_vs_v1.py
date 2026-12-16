"""v1 -> v2 equivalence: every replication run reproduced exactly.

Re-runs Public Health (S1-S3) and Economic Shock (S1-S4) for all 30 seeds, in BOTH this tree and a
checkout of the v1.0.0 release, and compares the full per-tick S/I/R series. Each tree runs in its
own process, so the two sets of modules never mix.

Run:  python tests/equivalence_vs_v1.py --v1 /path/to/v1.0.0/checkout
This is the Policy-layer part of the v2 equivalence test: the Analytics layer is still v1 here.
"""
import argparse, json, os, subprocess, sys

DRIVER = r'''
import importlib.util, json, os, sys
root = sys.argv[1]; sys.path.insert(0, root); os.chdir(root)
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(root, path))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
out = {}
for dom, mod in (("publichealth", "replication/run_replication.py"), ("economic", "replication/run_replication_economic.py")):
    m = load(mod, dom)
    for s, cfg in m.SCENARIOS.items():
        for seed in range(30):
            out[f"{dom}/{s}/{seed}"] = [[c["S"], c["I"], c["R"]] for c in m.run_single(os.path.join(root, cfg), seed=seed)]
json.dump(out, sys.stdout)
'''

def run_tree(root):
    p = subprocess.run([sys.executable, "-c", DRIVER, root], capture_output=True, text=True)
    if p.returncode: sys.exit(f"run failed in {root}:\n{p.stderr[-2000:]}")
    return json.loads(p.stdout)

ap = argparse.ArgumentParser(); ap.add_argument("--v1", required=True); a = ap.parse_args()
here = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
new, old = run_tree(here), run_tree(os.path.abspath(a.v1))
bad = [k for k in old if new.get(k) != old[k]]
print(f"runs compared: {len(old)}   identical: {len(old) - len(bad)}   different: {len(bad)}")
for k in bad[:10]: print("DIFFERENT:", k)
sys.exit(1 if bad or set(new) != set(old) else 0)
