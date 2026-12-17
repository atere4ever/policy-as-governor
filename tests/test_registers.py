"""Consistency of the three programme registers (docs/programme/).

    DEC-001  decision      DECISIONS.md
    EVD-001  evidence      EVIDENCE.md
    QA-001   assurance     QA_REGISTER.md

Structure checks always run. `--release` adds the release gate: nothing may be
Pending, uncommitted, Not started or In progress.

Run from the repository root:
    python tests/test_registers.py
    python tests/test_registers.py --release
"""
import os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(ROOT, "docs", "programme")
RELEASE = "--release" in sys.argv

ID = {"DEC": r"DEC-\d{3}", "EVD": r"EVD-\d{3}", "QA": r"QA-\d{3}"}
ANY_ID = re.compile(r"\b(?:DEC|EVD|QA)-\d{3}\b")
OLD_ID = re.compile(r"\b[DEQ]-\d{2}\b")          # retired format
DEC_STATUS = {"Agreed", "Superseded", "Open"}
EVD_STATUS = {"Pending", "Verified, uncommitted", "Verified", "Failed"}
QA_STATUS = {"Assured", "Assured with conditions", "In progress", "Not started"}
HASH = re.compile(r"^[0-9a-f]{7,40}$")


def table(fn):
    """Rows of the first markdown table that starts with an ID column, as dicts."""
    lines = open(os.path.join(DOCS, fn), encoding="utf-8").read().split("\n")
    head, rows = None, []
    for l in lines:
        if not l.startswith("|"):
            if head and rows:
                break
            continue
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if cells[0] == "ID":
            head = cells
        elif head and not set(l) <= set("|- "):
            if len(cells) != len(head):
                raise SystemExit(f"{fn}: row has {len(cells)} cells, header has {len(head)}: {l[:80]}")
            rows.append(dict(zip(head, cells)))
    if not rows:
        raise SystemExit(f"{fn}: no register table found")
    return rows


def refs(cell, kind):
    """IDs of a kind in a cell; the cell must be `None` or a clean list of IDs."""
    if cell.strip() == "None":
        return []
    found = re.findall(ID[kind], cell)
    leftover = re.sub(ID[kind], "", cell).replace(",", "").strip()
    if not found or leftover:
        raise ValueError(f"expected {kind} IDs or None, got {cell!r}")
    return found


results = []
def check(name, problems):
    ok = not problems
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name)
    for p in problems:
        print("    " + p)


dec, evd, qa = table("DECISIONS.md"), table("EVIDENCE.md"), table("QA_REGISTER.md")
DEC = {r["ID"]: r for r in dec}; EVD = {r["ID"]: r for r in evd}; QA = {r["ID"]: r for r in qa}

# 1. IDs well formed and unique
p = []
for fn, rows, kind in (("DECISIONS.md", dec, "DEC"), ("EVIDENCE.md", evd, "EVD"), ("QA_REGISTER.md", qa, "QA")):
    seen = set()
    for r in rows:
        if not re.fullmatch(ID[kind], r["ID"]): p.append(f"{fn}: bad ID {r['ID']!r}")
        if r["ID"] in seen: p.append(f"{fn}: duplicate {r['ID']}")
        seen.add(r["ID"])
check("IDs are well formed and unique in each register", p)

# 2. Status vocabulary
p = []
for rows, allowed, label in ((dec, DEC_STATUS, "DEC"), (evd, EVD_STATUS, "EVD"), (qa, QA_STATUS, "QA")):
    for r in rows:
        if r["Status"] not in allowed: p.append(f"{r['ID']}: status {r['Status']!r} not in {sorted(allowed)}")
check("every status is from its register's vocabulary", p)

# 3. Every ID mentioned anywhere in docs/programme exists; the retired format is gone
p = []
known = set(DEC) | set(EVD) | set(QA)
for fn in sorted(os.listdir(DOCS)):
    if not fn.endswith(".md"): continue
    for n, line in enumerate(open(os.path.join(DOCS, fn), encoding="utf-8"), 1):
        for i in ANY_ID.findall(line):
            if i not in known: p.append(f"{fn}:{n}: unknown ID {i}")
        for i in OLD_ID.findall(line):
            p.append(f"{fn}:{n}: retired ID format {i}")
check("every ID mentioned in docs/programme exists; no old-format IDs", p)

# 4. DEC <-> EVD links exist and are mirrored
p = []
try:
    d2e = {r["ID"]: refs(r["Evidence"], "EVD") for r in dec}
    e2d = {r["ID"]: refs(r["Decisions"], "DEC") for r in evd}
    for d, es in d2e.items():
        for e in es:
            if e not in EVD: p.append(f"{d} cites {e}, which does not exist")
            elif d not in e2d[e]: p.append(f"{d} cites {e}, but {e} does not list {d}")
    for e, ds in e2d.items():
        for d in ds:
            if d not in DEC: p.append(f"{e} cites {d}, which does not exist")
            elif e not in d2e[d]: p.append(f"{e} cites {d}, but {d} does not list {e}")
except ValueError as x:
    p.append(str(x))
check("decision and evidence links exist and are mirrored", p)

# 5. QA -> EVD links exist; assurance rests on evidence that passed
p = []
try:
    for r in qa:
        es = refs(r["Evidence"], "EVD")
        for e in es:
            if e not in EVD:
                p.append(f"{r['ID']} cites {e}, which does not exist")
            elif r["Status"] in ("Assured", "Assured with conditions") and EVD[e]["Status"] in ("Pending", "Failed"):
                p.append(f"{r['ID']} is {r['Status']} but {e} is {EVD[e]['Status']}")
except ValueError as x:
    p.append(str(x))
check("assurance cites existing evidence, and assured rows cite none that is Pending or Failed", p)

# 6. Every passed evidence row is covered by a QA row
p = []
cited = set()
for r in qa:
    try: cited |= set(refs(r["Evidence"], "EVD"))
    except ValueError: pass
for r in evd:
    if r["Status"].startswith("Verified") and r["ID"] not in cited:
        p.append(f"{r['ID']} is {r['Status']} but no QA row relies on it")
check("every verified evidence row is covered by an assurance row", p)

# 7. A Verified row names a commit; others do not claim one
p = []
for r in evd:
    c = r["Commit"]
    if r["Status"] == "Verified" and not HASH.match(c): p.append(f"{r['ID']} is Verified but Commit {c!r} is not a hash")
    if r["Status"] != "Verified" and c: p.append(f"{r['ID']} is {r['Status']} but has a commit {c!r}")
check("Verified evidence names a commit hash", p)

# 8. Decisions are never deleted: a Superseded one must name its successor in Basis
p = [f"{r['ID']} is Superseded but Basis names no DEC ID" for r in dec
     if r["Status"] == "Superseded" and not re.search(ID["DEC"], r["Basis"])]
check("a superseded decision names its successor", p)

if RELEASE:
    p = []
    for r in evd:
        if r["Status"] != "Verified": p.append(f"{r['ID']} is {r['Status']}")
    for r in qa:
        if r["Status"] not in ("Assured", "Assured with conditions"): p.append(f"{r['ID']} is {r['Status']}")
    for r in dec:
        if r["Status"] == "Open": p.append(f"{r['ID']} is Open")
    check("RELEASE: all evidence Verified with a commit, all assurance done, no open decision", p)
    # A condition is accepted only by a recorded decision that the row cites (QA release rule).
    decided = {r["ID"] for r in dec if r["Status"] == "Agreed"}
    u = []
    for r in qa:
        if r["Status"] == "Assured with conditions":
            cited = set(re.findall(r"DEC-\d{3}", r["Residual risk"])) & decided
            if not cited:
                u.append(f"{r['ID']}: condition with no agreed decision cited: {r['Residual risk'][:120]}")
    check("RELEASE: every condition is accepted or resolved by an agreed decision cited in its row", u)
    # R2 (QA-006): the CW2026 analysis is unchanged from v1.0.0, committed or not; and the release date (DEC-044).
    import datetime, subprocess
    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
    g = []
    if git("rev-parse", "--verify", "--quiet", "refs/tags/v1.0.0^{commit}").returncode:
        g.append("no v1.0.0 tag in this checkout, so R2 cannot be checked (a release is made from a git checkout)")
    else:
        d = git("diff", "--name-only", "v1.0.0", "--", "replication/analyse.py").stdout.split()
        if d: g.append("replication/analyse.py differs from v1.0.0 (QA-006, R2)")
    check("RELEASE: the CW2026 analysis code is unchanged from v1.0.0 (R2)", g)
    cff = open(os.path.join(ROOT, "CITATION.cff"), encoding="utf-8").read()
    m = re.search(r'^date-released:\s*"?(\d{4}-\d{2}-\d{2})"?', cff, re.M)
    v = re.search(r'^version:\s*"?([0-9][^"\s]*)"?', cff, re.M)
    tag = f"v{v.group(1)}" if v else "v2.0.0"                                       # the release CITATION.cff names
    t = git("for-each-ref", "--format=%(creatordate:short)", f"refs/tags/{tag}")    # that tag's own date
    want = t.stdout.strip() if t.returncode == 0 and t.stdout.strip() else datetime.date.today().isoformat()
    check(f"RELEASE: CITATION.cff date-released is the release date ({want})",
          [] if m and m.group(1) == want else [f"date-released is {m.group(1) if m else 'missing'}; set it to {want}"])

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
