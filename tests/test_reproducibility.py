"""Re-run a few seeds and compare, tick by tick, with the shipped raw CSVs.
Run from anywhere:  python tests/test_reproducibility.py   (about 10 s)"""
import csv, importlib.util, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
SEEDS = (0, 1, 7)
res = []


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def shipped(path, seed):
    rows = list(csv.reader(open(os.path.join(ROOT, path))))
    col = rows[0].index(f"seed_{seed}")
    return [int(r[col]) for r in rows[1:]]


def check(name, ok, detail=""):
    res.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok and detail else ""))


ph = load("replication/run_replication.py", "ph")
for s, cfg in ph.SCENARIOS.items():
    for seed in SEEDS:
        got = [c["I"] for c in ph.run_single(os.path.join(ROOT, cfg), seed=seed)]
        check(f"Public Health {s} seed {seed} matches shipped CSV", got == shipped(f"replication/outputs/{s}_raw_I.csv", seed))

eco = load("replication/run_replication_economic.py", "eco")
for s, cfg in eco.SCENARIOS.items():
    for seed in SEEDS[:2]:
        got = [c["I"] for c in eco.run_single(os.path.join(ROOT, cfg), seed=seed)]
        check(f"Economic {s} seed {seed} matches shipped CSV", got == shipped(f"replication/outputs_economic/{s}_raw_I.csv", seed))

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
