"""The shared core must name no domain concept (spec: reuse check, part 2).

Forbidden words come from three places, so that a new domain is covered the
moment it is added, without anyone remembering to edit this file:

  1. DERIVED: every lever name (`LeverSpec("name", ...)`), every indicator name
     and event field (`IndicatorSpec("name", family, "field", ...)`), every
     config key a domain reads (`cfg["key"]`, `cfg.get("key")`), and the name of
     every module under `domains/` (so `urban_mobility.py` forbids
     `urban_mobility`). Names shorter than three characters (the S, I and R
     indicators) are covered by the quoted baseline patterns instead.
  2. BASELINE: the v1 state labels and contagion vocabulary.
  3. SAFETY NET: Urban Mobility vocabulary, listed before that domain exists so
     the check is already armed when it is added.

The core is policy/, analytics/, dashboard/api_server.py and dashboard/app.py (decision DEC-003).
The second dashboard client, dashboard/shiny_app.py (DEC-040), is outside the core but is held to the same rule.
Run from the repository root:  python tests/test_core_domain_free.py"""
import ast, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE = ["policy", "analytics", os.path.join("dashboard", "api_server.py"), os.path.join("dashboard", "app.py")]
CLIENTS = [os.path.join("dashboard", "shiny_app.py")]       # clients of the API: not core, but domain-free too
# Words that name the domain-independent contract itself are never forbidden,
# even if a domain happens to reuse them.
ALLOWED = {"tick", "name", "kind", "default", "lo", "hi", "choices", "doc", "values", "float", "int", "bool",
           "choice", "cells", "fields", "levers", "config", "schedule", "events", "state", "type", "grid",
           "width", "height"}
BASELINE = [r'"S"', r'"I"', r'"R"', r"'S'", r"'I'", r"'R'", r"\bhealth_state\b", r"\bquadrants?\b",
            r"\binfect\w*", r"\bsusceptible\b", r"\brecovered\b"]
# `queue` alone is not forbidden: Python's queue module backs the telemetry buffer (DEC-015).
SAFETY_NET = [r"\btrips?\b", r"\bqueue_length\b", r"\bqueued_\w+", r"\btransit_queue\w*", r"\btransit\b", r"\bcongestion\w*", r"\bcommut\w*",
              r"\bbridges?\b", r"\brivers?\b", r"\btoll\w*", r"\boffpeak\w*", r"\bclosed_zones\b",
              r"\bzones?\b", r"\bmode_share\b", r"\bvalue_of_time\b"]


def derive():
    """(literals, sources) found in domains/*.py."""
    found, ddir = {}, os.path.join(ROOT, "domains")
    for fn in sorted(os.listdir(ddir)):
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        mod = fn[:-3]
        found[mod.lstrip("_")] = f"module domains/{fn}"
        tree = ast.parse(open(os.path.join(ddir, fn), encoding="utf-8").read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                f = n.func
                fname = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
                if fname == "LeverSpec" and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    found[n.args[0].value] = f"lever in domains/{fn}"
                if fname == "IndicatorSpec":
                    kw = {k.arg: k.value for k in n.keywords}
                    for node in ([n.args[0]] if n.args else []) + ([kw["name"]] if "name" in kw else []):
                        if isinstance(node, ast.Constant) and isinstance(node.value, str):
                            found[node.value] = f"indicator in domains/{fn}"
                    fld = n.args[2] if len(n.args) > 2 else kw.get("field")
                    if isinstance(fld, ast.Constant) and isinstance(fld.value, str):
                        found[fld.value] = f"event field in domains/{fn}"
                if fname == "get" and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    found[n.args[0].value] = f"config key in domains/{fn}"
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
                found[n.slice.value] = f"config key in domains/{fn}"
    return {k: v for k, v in found.items() if k not in ALLOWED and len(k) >= 3 and re.fullmatch(r"\w+", k)}


def core_files():
    files = []
    for c in CORE:
        p = os.path.join(ROOT, c)
        if os.path.isdir(p):
            files += [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs if f.endswith(".py")]
        else:
            files.append(p)
    return files


def scan(files, patterns):
    hits = []
    for f in files:
        for n, line in enumerate(open(f, encoding="utf-8"), 1):
            for pat, why in patterns:
                if re.search(pat, line, re.I):
                    hits.append(f"{os.path.relpath(f, ROOT)}:{n}: [{why}] {line.strip()}")
    return hits


if __name__ == "__main__":
    derived = derive()
    patterns = ([(rf"\b{re.escape(k)}\b", f"derived: {v}") for k, v in derived.items()]
                + [(p, "baseline") for p in BASELINE] + [(p, "safety net") for p in SAFETY_NET])
    hits = scan(core_files(), patterns)
    ok = not hits
    print(("PASS " if ok else "FAIL ") + f"no domain literals in {', '.join(CORE)}")
    for h in hits: print("   ", h)
    # Guard: a broken derivation would silently forbid nothing.
    guard = len(derived) >= 5 and {"closed_quadrants", "campaign_intensity", "resource_multiplier", "health_state"} <= set(derived)
    print(("PASS " if guard else "FAIL ") + f"derivation found {len(derived)} domain words (levers, config keys, module names)")
    client_hits = scan([os.path.join(ROOT, c) for c in CLIENTS if os.path.exists(os.path.join(ROOT, c))], patterns)
    cok = not client_hits
    print(("PASS " if cok else "FAIL ") + f"no domain literals in {', '.join(CLIENTS)}")
    for h in client_hits: print("   ", h)
    print(f"\n{int(ok) + int(guard) + int(cok)}/3 passed"); sys.exit(0 if ok and guard and cok else 1)
