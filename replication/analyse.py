"""
replication/analyse.py

Reproduces the paper's replication statistics from the raw per-tick CSVs:
final-tick mean +/- SD per scenario, and all pairwise PAIRED t-tests (same
seed in both scenarios), with a Bonferroni-corrected threshold.

Usage (from the repository root):
    python replication/analyse.py                 # both domains
    python replication/analyse.py publichealth
    python replication/analyse.py economic

Reads  replication/outputs/<S>_raw_I.csv           (Public Health: S1-S3)
       replication/outputs_economic/<S>_raw_I.csv  (Economic Shock: S1-S4)
Writes stats_pairwise.csv next to the inputs. Needs scipy.
"""

import csv
import itertools
import os
import sys

from scipy import stats

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOMAINS = {
    "publichealth": ("Public Health", os.path.join(ROOT, "replication", "outputs"), ["S1", "S2", "S3"]),
    "economic": ("Economic Shock", os.path.join(ROOT, "replication", "outputs_economic"), ["S1", "S2", "S3", "S4"]),
}
ALPHA = 0.05


def read_raw(path):
    """Return {seed_column: [value per tick]}; ticks are rows."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    return {name: [float(r[i]) for r in body] for i, name in enumerate(header) if i > 0}


def mean(xs):
    return sum(xs) / len(xs)


def sd(xs):  # sample SD (n - 1)
    m = mean(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5


def analyse(domain):
    label, directory, scenarios = DOMAINS[domain]
    raw = {s: read_raw(os.path.join(directory, f"{s}_raw_I.csv")) for s in scenarios}
    seeds = list(raw[scenarios[0]])
    final = {s: [raw[s][k][-1] for k in seeds] for s in scenarios}

    summary = {s: (mean(final[s]), sd(final[s])) for s in scenarios}
    pairs = list(itertools.combinations(scenarios, 2))
    alpha_bonf = ALPHA / len(pairs)
    tests = []
    for a, b in pairs:
        t, p = stats.ttest_rel(final[a], final[b])
        tests.append({"a": a, "b": b, "df": len(seeds) - 1, "t": float(t), "p": float(p),
                      "significant_uncorrected": p < ALPHA, "significant_bonferroni": p < alpha_bonf})
    return {"label": label, "directory": directory, "n": len(seeds), "summary": summary,
            "tests": tests, "alpha_bonferroni": alpha_bonf}


def report(domain):
    r = analyse(domain)
    print(f"\n{r['label']}  (final tick, n = {r['n']} seeds)")
    print("  Scenario   mean   SD")
    for s, (m, d) in r["summary"].items():
        print(f"  {s:<9} {m:5.1f}  {d:4.1f}")
    print(f"  Paired t-tests; Bonferroni alpha = {r['alpha_bonferroni']:.4f} ({len(r['tests'])} comparisons)")
    for t in r["tests"]:
        flag = "significant after correction" if t["significant_bonferroni"] else (
            "significant uncorrected only" if t["significant_uncorrected"] else "not significant")
        print(f"  {t['a']} vs {t['b']}: t({t['df']}) = {t['t']:6.2f}, p = {t['p']:.4g}   {flag}")
    out = os.path.join(r["directory"], "stats_pairwise.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["a", "b", "df", "t", "p", "significant_uncorrected", "significant_bonferroni", "alpha_bonferroni"])
        for t in r["tests"]:
            w.writerow([t["a"], t["b"], t["df"], f"{t['t']:.4f}", f"{t['p']:.6f}",
                        t["significant_uncorrected"], t["significant_bonferroni"], f"{r['alpha_bonferroni']:.6f}"])
    print(f"  wrote {os.path.relpath(out, ROOT)}")
    return r


if __name__ == "__main__":
    which = sys.argv[1:] or list(DOMAINS)
    for d in which:
        if d not in DOMAINS:
            raise SystemExit(f"unknown domain {d!r}; choose from {list(DOMAINS)}")
        report(d)
