"""v2 Aggregator against the v1.0.0 release Aggregator, on real event streams.

Every replication run (Public Health 3 x 30, Economic Shock 4 x 30 = 210 runs)
is simulated once and its per-tick agent events recorded. Each stream is then
fed, tick by tick, to the v1.0.0 Aggregator and to the v2 Aggregator with the
domain's declared indicators, at aggregation intervals 1, 5 and 10. Every
snapshot, and the value served to /status after every tick, must be equal.

The reference file is tests/reference/telemetry_v1.py, extracted from the
v1.0.0 tag. Run from the repository root:  python tests/test_analytics_reference.py"""
import importlib.util, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from analytics.telemetry import Aggregator, PlainListBuffer
import agents.agent as agent_mod
import agents.economic_agent as econ_mod
import domains.public_health as ph
import domains.economic_shock as ec


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


v1 = load("tests/reference/telemetry_v1.py", "telemetry_v1")
res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))


def record(runner, pop_cls, cfg_path, seed):
    """Run one replication and return the agent events emitted at each tick."""
    ticks, orig = [], pop_cls.step_all
    def spy(self, *a, **k):
        ev = orig(self, *a, **k); ticks.append(list(ev)); return ev
    pop_cls.step_all = spy
    try:
        runner.run_single(os.path.join(ROOT, cfg_path), seed=seed)
    finally:
        pop_cls.step_all = orig
    return ticks


def compare(ticks, indicators, interval):
    a = v1.Aggregator(v1.PlainListBuffer(), interval_ticks=interval)
    b = Aggregator(indicators, PlainListBuffer(), interval_ticks=interval)
    # v2 initial snapshot adds tick=None for a consistent shape (#5);
    # every computed snapshot below must still equal v1 exactly.
    if {"tick": None, **a.latest_metrics} != b.latest_metrics:
        return "initial latest_metrics differ"
    for t, ev in enumerate(ticks):
        a.collect(ev); b.collect(ev)
        sa, sb = a.maybe_aggregate(t), b.maybe_aggregate(t)
        if sa != sb or (sa is not None and list(sa) != list(sb)):
            return f"tick {t}: v1 {sa} v2 {sb}"
        if a.latest_metrics != b.latest_metrics:
            return f"tick {t}: latest_metrics differ"
    return None


for label, runner_path, pop_cls, dom in (
        ("Public Health", "replication/run_replication.py", agent_mod.AgentPopulation, ph),
        ("Economic Shock", "replication/run_replication_economic.py", econ_mod.FirmPopulation, ec)):
    runner = load(runner_path, label.replace(" ", "_"))
    runs, bad, snaps = 0, [], 0
    for scen, cfg in runner.SCENARIOS.items():
        for seed in range(runner.N_SEEDS):
            ticks = record(runner, pop_cls, cfg, seed)
            runs += 1
            for interval in (1, 5, 10):
                why = compare(ticks, dom.indicators({}), interval)
                snaps += sum(1 for t in range(len(ticks)) if t % interval == 0)
                if why:
                    bad.append(f"{scen} seed {seed} interval {interval}: {why}")
    check(f"{label}: every snapshot equal to v1.0.0 ({runs} runs x intervals 1, 5, 10; {snaps} snapshots)",
          not bad, "; ".join(bad[:3]))

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
