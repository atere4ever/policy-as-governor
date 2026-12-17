"""
benchmark/h3_v2_vs_v1.py   (M7, H3 on v2, EVD-012; protocol DEC-041, amended by DEC-042 before the next timing run)

H3 asks what the interval-batched (decoupled) analytics path costs against
aggregating every tick. CW2026 reported 4 to 7% on one machine. A v2 figure
measured on another machine, on another day, cannot be compared with that
directly, so this script times v1.0.0 and v2 side by side, in the same session,
on the same machine, interleaved:

  * each tree runs its own benchmark/run_benchmark.py functions (run_synchronous,
    run_decoupled) in its own process, so the two sets of modules never mix;
    v2's synchronous comparator is the fair one-pass count (DEC-025);
  * for every population size and trial, the four cells (v1 sync, v1 decoupled,
    v2 sync, v2 decoupled) use the same seed (1000 * n + trial) and run in an
    order rotated from trial to trial, so slow drift in the machine falls evenly
    (the trial count should be a multiple of 4 so the rotation is balanced; default 12);
  * overhead per trial = decoupled / synchronous - 1, within one tree, so each
    tree is its own control;
  * reported per size: each tree's mean overhead with a 95% t interval, and the
    paired difference v2 minus v1 with its 95% t interval. No pass threshold:
    the figures are reported against the paper's 4 to 7% and against v1.0.0
    measured alongside;
  * noise report (DEC-042): the coefficient of variation of each tree's synchronous time
    across the trials of a size. A size where either exceeds NOISY_CV_PCT is marked noisy: the
    machine was not quiet enough for that size, and no conclusion is drawn from it.

Usage (from the repository root, with a v1.0.0 checkout):
    python benchmark/h3_v2_vs_v1.py --v1 <v1.0.0 checkout> [--trials 12] [--label windows]
Writes benchmark/outputs/h3_v2_vs_v1_<label>_trials.csv, _summary.csv and _summary.md.

Rebuild the summary of an earlier run from its trials file, with no timing (needs the run's _summary.md
for the machine line, or --env):
    python benchmark/h3_v2_vs_v1.py --summarise <label>
"""
import argparse
import csv
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(HERE, "benchmark", "outputs")
SIZES = [100, 500, 1000, 5000, 10000]
NOISY_CV_PCT = 3.0

WORKER = r'''
import json, os, sys
root = sys.argv[1]; sys.path.insert(0, root); os.chdir(root)
import benchmark.run_benchmark as b
for line in sys.stdin:
    c = json.loads(line)
    f = b.run_synchronous if c["arm"] == "sync" else b.run_decoupled
    print(json.dumps({"elapsed": f(c["n"], c["seed"])}), flush=True)
'''


class Worker:
    def __init__(self, root):
        self.p = subprocess.Popen([sys.executable, "-c", WORKER, root], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)

    def time(self, arm, n, seed):
        self.p.stdin.write(json.dumps({"arm": arm, "n": n, "seed": seed}) + "\n"); self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            sys.exit("a benchmark worker stopped; run it by hand to see the error")
        return json.loads(line)["elapsed"]

    def close(self):
        self.p.stdin.close(); self.p.wait()


def ci95(xs):
    """Mean and the half-width of a 95% t interval."""
    from scipy import stats
    m = statistics.mean(xs)
    if len(xs) < 2:
        return m, float("nan")
    return m, stats.t.ppf(0.975, len(xs) - 1) * statistics.stdev(xs) / math.sqrt(len(xs))


def cv_pct(xs):
    """Coefficient of variation of the synchronous times, in per cent."""
    return 100 * statistics.stdev(xs) / statistics.mean(xs) if len(xs) > 1 else float("nan")


def summarise(rows, sizes, trials):
    """Per size: overhead means and intervals, the paired difference, and the noise report."""
    summary = []
    for n in sizes:
        of = lambda t, k: [float(r[k]) for r in rows if r["tree"] == t and int(r["n_agents"]) == n]
        ov = {t: of(t, "overhead") for t in ("v1", "v2")}
        (m1, h1), (m2, h2) = ci95(ov["v1"]), ci95(ov["v2"])
        md, hd = ci95([y - x for x, y in zip(ov["v1"], ov["v2"])])
        c1, c2 = cv_pct(of("v1", "sync_s")), cv_pct(of("v2", "sync_s"))
        summary.append({"n_agents": n, "trials": trials,
                        "v1_overhead_pct": round(100 * m1, 2), "v1_ci95_pct": round(100 * h1, 2),
                        "v2_overhead_pct": round(100 * m2, 2), "v2_ci95_pct": round(100 * h2, 2),
                        "v2_minus_v1_pct": round(100 * md, 2), "diff_ci95_pct": round(100 * hd, 2),
                        "v1_sync_cv_pct": round(c1, 2), "v2_sync_cv_pct": round(c2, 2),
                        "noisy": "yes" if max(c1, c2) > NOISY_CV_PCT else "no"})
    return summary


def write_summary(base, summary, trials, label, env):
    with open(base + "_summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()), lineterminator="\n"); w.writeheader(); w.writerows(summary)
    lines = [f"# H3 on v2: decoupling overhead, v1.0.0 and v2 measured together ({label})", "",
             f"{env}. {trials} trials per size, 100 ticks, aggregation every 10 ticks; cell order rotated per trial.",
             "Overhead = decoupled / synchronous - 1, within each tree. 95% t intervals. CW2026 reported 4 to 7%.",
             f"Noise: coefficient of variation of the synchronous time across trials; a size above {NOISY_CV_PCT:g}% in either tree is marked noisy and supports no conclusion.", "",
             "| Agents | v1.0.0 overhead | v2 overhead | v2 minus v1 | Sync time CV (v1, v2) | Quiet enough |",
             "|---|---|---|---|---|---|"]
    for s in summary:
        lines.append(f"| {s['n_agents']:,} | {s['v1_overhead_pct']:+.1f}% ± {s['v1_ci95_pct']:.1f} | "
                     f"{s['v2_overhead_pct']:+.1f}% ± {s['v2_ci95_pct']:.1f} | "
                     f"{s['v2_minus_v1_pct']:+.1f} points ± {s['diff_ci95_pct']:.1f} | "
                     f"{s['v1_sync_cv_pct']:.1f}%, {s['v2_sync_cv_pct']:.1f}% | {'no (noisy)' if s['noisy'] == 'yes' else 'yes'} |")
    quiet = [s for s in summary if s["noisy"] == "no"]
    lines += ["", f"{len(quiet)} of {len(summary)} sizes were quiet enough to read." if quiet else
              "No size was quiet enough to read: repeat on a quieter machine."]
    with open(base + "_summary.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def summarise_only(label, env):
    base = os.path.join(OUT, f"h3_v2_vs_v1_{label}")
    with open(base + "_trials.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    sizes = sorted({int(r["n_agents"]) for r in rows})
    trials = len({int(r["trial"]) for r in rows})
    if env is None:
        m = re.search(r"^(Linux|Windows|Darwin)[^\n]*?(?=\. \d+ trials per size)", open(base + "_summary.md", encoding="utf-8").read(), re.M)
        if not m:
            sys.exit("no machine line found in the earlier _summary.md; pass --env")
        env = m.group(0)
    write_summary(base, summarise(rows, sizes, trials), trials, label, env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--v1")
    ap.add_argument("--trials", type=int, default=12)
    ap.add_argument("--sizes", default=",".join(map(str, SIZES)))
    ap.add_argument("--label", default=platform.system().lower())
    ap.add_argument("--summarise", metavar="LABEL", help="rebuild the summary of an earlier run from its trials file")
    ap.add_argument("--env", help="machine line for --summarise when there is no earlier summary")
    a = ap.parse_args()
    if a.summarise:
        return summarise_only(a.summarise, a.env)
    if not a.v1:
        ap.error("--v1 is required to run the benchmark")
    if a.trials % 4:
        print(f"note: {a.trials} trials is not a multiple of 4, so the rotated cell order is not balanced")
    sizes = [int(s) for s in a.sizes.split(",")]
    trees = {"v1": Worker(os.path.abspath(a.v1)), "v2": Worker(HERE)}
    cells = [("v1", "sync"), ("v1", "dec"), ("v2", "sync"), ("v2", "dec")]
    for t, arm in cells:                                     # warm-up, not recorded
        trees[t].time(arm, 100, 0)
    rows = []
    t0 = time.time()
    for n in sizes:
        for trial in range(a.trials):
            seed = 1000 * n + trial
            k = trial % len(cells)
            got = {}
            for t, arm in cells[k:] + cells[:k]:             # order rotated per trial
                got[(t, arm)] = trees[t].time(arm, n, seed)
            for t in ("v1", "v2"):
                rows.append({"tree": t, "n_agents": n, "trial": trial, "seed": seed,
                             "sync_s": round(got[(t, "sync")], 6), "decoupled_s": round(got[(t, "dec")], 6),
                             "overhead": round(got[(t, "dec")] / got[(t, "sync")] - 1, 6)})
        print(f"n = {n}: {a.trials} trials done ({time.time() - t0:.0f} s)", flush=True)
    for w in trees.values():
        w.close()

    os.makedirs(OUT, exist_ok=True)
    base = os.path.join(OUT, f"h3_v2_vs_v1_{a.label}")
    with open(base + "_trials.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    env = f"{platform.system()} {platform.release()}, {platform.processor() or platform.machine()}, Python {platform.python_version()}, {os.cpu_count()} logical CPUs"
    write_summary(base, summarise(rows, sizes, a.trials), a.trials, a.label, env)


if __name__ == "__main__":
    main()
