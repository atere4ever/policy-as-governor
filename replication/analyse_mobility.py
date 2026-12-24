"""
replication/analyse_mobility.py   (Urban Mobility, M6; pre-registered, DEC-006)

Reads replication/outputs_mobility/<scenario>_runs.csv (from
run_replication_mobility.py) and reports, for M2 to M5 against M1 on the 30 paired
seeds:

  primary    mean trip time in the final window (the last full cycle): paired t-test,
             effect size d_z = mean difference / SD of the differences. Bonferroni is the
             primary correction (alpha = 0.05 / 4 = 0.0125); Holm is the pre-registered
             sensitivity check.
  beside it  trips completed and trips failed in the final window, for every scenario,
             because a closure that makes long trips fail can lower mean trip time
  secondary  peak road queue, peak transit queue, car share, mean car and transit trip
             times: descriptive only, no tests
  minimum    runs with fewer completed trips in the final window than the pre-registered
             minimum are listed and kept, never dropped

Every result is reported whatever it shows. Writes stats_mobility.csv and
results_mobility.md in the same folder.
"""
import csv
import math
import os
import sys

from scipy import stats

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from replication.run_replication_mobility import SCENARIOS, OUT
from scenarios.run_scenario_mobility import load

ALPHA, K = 0.05, 4
PRIMARY = "final_mean_trip_time"
BESIDE = ["final_trips_completed", "final_trips_failed"]
SECONDARY = ["final_peak_road_queue", "final_peak_transit_queue", "final_car_share",
             "final_mean_car_trip_time", "final_mean_transit_trip_time"]


EXPECTED_SEEDS = list(range(30))   # the pre-registered paired seeds (DEC-006)


def read(name, out_dir=None):
    """One scenario's runs keyed by seed, asserting the pre-registered set.

    A truncated, duplicated or extra-seed input must fail loudly here:
    silently intersecting seed sets would still produce a report headed
    "30 paired seeds" from fewer, or different, runs.
    """
    path = os.path.join(out_dir or OUT, f"{name}_runs.csv")
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    seeds = []
    for r in rows:
        try:
            seeds.append(int(r["seed"]))
        except (KeyError, TypeError, ValueError):
            raise SystemExit(f"{path}: row with missing or non-integer seed: {r!r}")
    dup = sorted({s for s in seeds if seeds.count(s) > 1})
    if dup:
        raise SystemExit(f"{path}: duplicate seed rows {dup}; expected exactly seeds 0-29")
    if sorted(seeds) != EXPECTED_SEEDS:
        missing = [s for s in EXPECTED_SEEDS if s not in seeds]
        extra = [s for s in seeds if s not in EXPECTED_SEEDS]
        raise SystemExit(
            f"{path}: expected exactly seeds 0-29, got {len(seeds)} rows "
            f"(missing {missing}, extra {extra})")
    runs = {int(r["seed"]): r for r in rows}
    for s in EXPECTED_SEEDS:
        if num(runs[s].get(PRIMARY)) is None:
            raise SystemExit(f"{path}: seed {s} has no {PRIMARY} value")
    return runs


def num(v):
    return None if v in ("", None) else float(v)


def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
    return m, sd


def holm(pvals):
    """Holm step-down: which hypotheses are rejected at family-wise alpha."""
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    reject = [False] * len(pvals)
    for rank, i in enumerate(order):
        if pvals[i] <= ALPHA / (len(pvals) - rank):
            reject[i] = True
        else:
            break
    return reject


def main():
    runs = {n: read(n) for n in SCENARIOS}
    base = runs[SCENARIOS[0]]
    min_trips = load(os.path.join(ROOT, "config", "mobility", f"{SCENARIOS[0]}.yaml"))["run"]["min_final_trips"]
    rows, pvals = [], []
    for name in SCENARIOS[1:]:
        r = runs[name]
        # read() has asserted exactly seeds 0-29 with a primary value in
        # every scenario, so the pairing is the full pre-registered set.
        pairs = [(num(base[s][PRIMARY]), num(r[s][PRIMARY])) for s in EXPECTED_SEEDS]
        assert len(pairs) == 30 and all(a is not None and b is not None for a, b in pairs)
        diffs = [b - a for a, b in pairs]
        m, sd = mean_sd(diffs)
        t, p = stats.ttest_rel([b for _, b in pairs], [a for a, _ in pairs])
        dz = m / sd if sd else float("nan")
        pvals.append(p)
        rows.append({"comparison": f"{name} vs {SCENARIOS[0]}", "n_pairs": len(pairs), "mean_difference": m,
                     "sd_difference": sd, "t": t, "df": len(pairs) - 1, "p": p, "d_z": dz,
                     "bonferroni_alpha": ALPHA / K, "significant_bonferroni": p < ALPHA / K})
    for row, rej in zip(rows, holm(pvals)):
        row["significant_holm"] = rej
    with open(os.path.join(OUT, "stats_mobility.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n"); w.writeheader(); w.writerows(rows)

    lines = ["# Urban Mobility results (M1 to M5, 30 paired seeds)", "",
             "Synthetic and uncalibrated. Pre-registered plan: DEC-006 and DEC-036; every result reported.", "",
             f"## Primary: {PRIMARY} (paired t-tests against M1; Bonferroni alpha = {ALPHA / K}; Holm as a check)", "",
             "| Comparison | Mean difference | SD | t (df) | p | d_z | Bonferroni | Holm |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['comparison']} | {r['mean_difference']:+.3f} | {r['sd_difference']:.3f} | "
                     f"{r['t']:.2f} ({r['df']}) | {r['p']:.4g} | {r['d_z']:+.2f} | "
                     f"{'yes' if r['significant_bonferroni'] else 'no'} | {'yes' if r['significant_holm'] else 'no'} |")
    lines += ["", "## Every scenario: mean (SD) over 30 seeds, final window", "",
              "| Scenario | " + " | ".join([PRIMARY] + BESIDE + SECONDARY) + " |", "|---" * (2 + len(BESIDE) + len(SECONDARY)) + "|"]
    for name in SCENARIOS:
        cells = []
        for k in [PRIMARY] + BESIDE + SECONDARY:
            m, sd = mean_sd([num(v[k]) for v in runs[name].values()])
            cells.append("n/a" if m is None else f"{m:.3f} ({sd:.3f})")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    low = [(n, s) for n in SCENARIOS for s, v in runs[n].items() if num(v["final_trips_completed"]) < min_trips]
    lines += ["", f"## Runs below the pre-registered minimum of {min_trips} completed trips in the final window", "",
              ("None." if not low else ", ".join(f"{n} seed {s}" for n, s in low) + ". Kept in every figure above.")]
    with open(os.path.join(OUT, "results_mobility.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
