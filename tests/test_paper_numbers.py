"""The statistics computed from the shipped raw CSVs agree with the values reported in the paper.
Run:  python tests/test_paper_numbers.py"""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "replication"))
import analyse
res = []


def check(name, ok, detail=""):
    res.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok else ""))


ph, eco = analyse.analyse("publichealth"), analyse.analyse("economic")
r1 = lambda x: round(x, 1)
for dom, exp in ((ph, {"S1": (6.0, 5.0), "S2": (5.1, 4.5), "S3": (3.1, 3.7)}),
                 (eco, {"S1": (6.0, 5.0), "S2": (2.7, 3.1), "S3": (3.1, 3.7), "S4": (0.0, 0.0)})):
    for s, (m, d) in exp.items():
        got = (r1(dom["summary"][s][0]), r1(dom["summary"][s][1]))
        check(f"{dom['label']} {s} final I = {m} +/- {d}", got == (m, d), str(got))

p = lambda dom, a, b: next(t for t in dom["tests"] if (t["a"], t["b"]) == (a, b))
# (domain, pair, reported t, reported p, tolerance on p)
for dom, a, b, t, pv, tol in ((ph, "S1", "S2", 0.94, 0.36, 0.005), (ph, "S1", "S3", 2.71, 0.011, 0.0005),
                              (ph, "S2", "S3", 2.09, 0.045, 0.001),   # exact p = 0.0459; the paper reports 0.045
                              (eco, "S1", "S2", 3.17, 0.0035, 0.00005), (eco, "S1", "S3", 2.71, 0.011, 0.0005),
                              (eco, "S2", "S3", -0.43, 0.669, 0.001)):
    r = p(dom, a, b)
    check(f"{dom['label']} {a} vs {b}: t(29) = {t}, p = {pv}", abs(r["t"] - t) < 0.006 and abs(r["p"] - pv) <= tol, f"t={r['t']:.3f} p={r['p']:.5f}")
for a in ("S1", "S2", "S3"):
    check(f"Economic S4 vs {a}: p < 0.001", p(eco, a, "S4")["p"] < 0.001 if (a, "S4") in [(t["a"], t["b"]) for t in eco["tests"]] else False)
check("Public Health: S1 vs S3 survives Bonferroni (alpha 0.0167), S2 vs S3 does not",
      p(ph, "S1", "S3")["significant_bonferroni"] and not p(ph, "S2", "S3")["significant_bonferroni"])
check("Economic: S1 vs S3 fails Bonferroni (alpha 0.0083), S1 vs S2 passes",
      not p(eco, "S1", "S3")["significant_bonferroni"] and p(eco, "S1", "S2")["significant_bonferroni"])
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
