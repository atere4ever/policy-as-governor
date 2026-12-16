"""The shared core must name no domain concept (spec: reuse check, part 2).
Milestone 2 covers policy/ and dashboard/api_server.py; analytics/ and
dashboard/app.py are added when milestone 3 makes them generic.
Run from the repository root:  python tests/test_core_domain_free.py"""
import os, re, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE = ["policy", os.path.join("dashboard", "api_server.py")]
# Fixed list of domain literals. Each new domain adds its names here.
LITERALS = [r'"S"', r'"I"', r'"R"', r"'S'", r"'I'", r"'R'",
            r"\bhealth_state\b", r"\bclosed_quadrants\b", r"\bcampaign_intensity\b", r"\bresource_multiplier\b",
            r"\bquadrants?\b", r"\binfect\w*", r"\bsusceptible\b", r"\brecovered\b"]
files = []
for c in CORE:
    p = os.path.join(ROOT, c)
    if os.path.isdir(p):
        files += [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs if f.endswith(".py")]
    else:
        files.append(p)
hits = []
for f in files:
    for n, line in enumerate(open(f, encoding="utf-8"), 1):
        for pat in LITERALS:
            if re.search(pat, line, re.I):
                hits.append(f"{os.path.relpath(f, ROOT)}:{n}: {line.strip()}")
ok = not hits
print(("PASS " if ok else "FAIL ") + f"no domain literals in {', '.join(CORE)}")
for h in hits: print("   ", h)
print(f"\n{int(ok)}/1 passed"); sys.exit(0 if ok else 1)
