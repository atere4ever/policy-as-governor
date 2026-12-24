"""
replication/mobility_freeze.py   (Urban Mobility, M5 gate B-506)

The freeze of the evaluation plan: every file that decides what M1 to M5 compute
and how the results are analysed, with its SHA-256. That includes the shared Policy
and Analytics layers, which apply the lever schedule and shape the snapshots, and
this script, which enforces the freeze. The manifest is written once, when the
baseline meets the sanity criteria and the lever settings are chosen, and is
committed with them; the commit is tagged `m5-freeze` and its hash is recorded in
the registers.

Hashes are taken after CRLF to LF normalisation, so a Windows checkout verifies.
The intervention runner refuses to run M2 to M5 while any file differs from the
manifest, or, in a git checkout, from the commit tagged `m5-freeze` (DEC-036).
Post-release maintenance may change a frozen file (DEC-049): the manifest and
tag remain the historical record of the plan that produced the published
results, differences() verifies the manifest against the tagged commit, and
plan_differences() still reports working-tree drift, so a confirmatory
re-run on changed code is refused until a new freeze is made. The
manifest alone could be rewritten together with a changed file, and a tag can be moved
with `git tag -f`; so the close-out records the freeze commit's hash in
config/mobility/FREEZE.commit, and the runner requires the tag to still point at it.
Moving the tag would then also mean editing that record, which is a visible commit.

  python replication/mobility_freeze.py           verify (exit 1 on any difference)
  python replication/mobility_freeze.py --write   write the manifest (the freeze itself)
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MANIFEST = os.path.join(ROOT, "config", "mobility", "FREEZE.sha256")
TAG = "m5-freeze"
# The freeze commit's full hash, recorded in the M5 close-out (after the tag exists). The runner
# requires the tag to still point at it, so a tag moved with `git tag -f` is caught (DEC-036).
PINNED = os.path.join(ROOT, "config", "mobility", "FREEZE.commit")
FROZEN = [
    "config/mobility/M1_baseline.yaml",
    "config/mobility/M2_zone_closure.yaml",
    "config/mobility/M3_congestion_charge.yaml",
    "config/mobility/M4_transit_capacity.yaml",
    "config/mobility/M5_offpeak_campaign.yaml",
    "domains/urban_mobility.py",
    "agents/commuter.py",
    "environment/road_network.py",
    "environment/transit.py",
    "environment/grid.py",
    "scenarios/run_scenario_mobility.py",
    "replication/run_replication_mobility.py",
    "replication/analyse_mobility.py",
    "replication/sanity_mobility.py",
    "replication/mobility_freeze.py",
    "config/mobility/EXPECTED_DIRECTIONS.md",
    "policy/policy_layer.py",
    "analytics/indicators.py",
    "analytics/telemetry.py",
]


def digest(rel: str) -> str:
    with open(os.path.join(ROOT, rel), "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def read_manifest():
    if not os.path.exists(MANIFEST):
        return None
    out = {}
    for line in open(MANIFEST, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#"):
            h, p = line.split(None, 1)
            out[p] = h
    return out


def _tag_digest(rel: str):
    """SHA-256 of `rel` as committed at the freeze tag, or None if the tag
    or git is unavailable (an unpacked archive, or before the freeze)."""
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        return None
    try:
        r = subprocess.run(["git", "-C", ROOT, "show", f"{TAG}:{rel}"],
                           capture_output=True)
    except FileNotFoundError:
        return None
    if r.returncode:
        return None
    return hashlib.sha256(r.stdout.replace(b"\r\n", b"\n")).hexdigest()


def differences():
    """[] when the manifest matches the frozen plan; otherwise what differs.

    In a git checkout with the freeze tag, the manifest is verified against
    the tagged commit: it is the historical record of the plan that was
    run, and post-release maintenance changing a frozen file (DEC-049)
    does not rewrite it. Working-tree drift from the freeze is reported
    separately by git_differences()/plan_differences(), which is what
    refuses a confirmatory re-run on changed code. Without the tag (an
    unpacked archive), the manifest is verified against the working tree,
    as before.
    """
    m = read_manifest()
    if m is None:
        return ["no manifest: the evaluation plan has not been frozen"]
    out = []
    if set(m) != set(FROZEN):
        out.append(f"manifest lists {sorted(set(m) ^ set(FROZEN))} differently from the frozen file list")
    for p in FROZEN:
        if p not in m:
            continue
        frozen = _tag_digest(p)
        if frozen is not None:
            if frozen != m[p]:
                out.append(f"{p} in the manifest differs from the commit tagged {TAG}")
        elif not os.path.exists(os.path.join(ROOT, p)) or digest(p) != m[p]:
            out.append(f"{p} differs from the freeze")
    return out


def git_differences(root=ROOT, tag=TAG, files=None):
    """[] when every frozen file equals the one in the commit tagged `tag` (or when this is not a git
    checkout, such as an unpacked archive, where the manifest alone applies); otherwise what differs."""
    files = FROZEN if files is None else files
    if not os.path.isdir(os.path.join(root, ".git")):
        return []
    def git(*a):
        return subprocess.run(["git", "-C", root, *a], capture_output=True, text=True)
    try:
        r = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
        if r.returncode:
            return [f"no tag {tag}: commit the freeze and tag it before any intervention run"]
        d = git("diff", "--name-only", tag, "--", *files)
    except FileNotFoundError:
        # A git checkout with no git program: the tag cannot be checked, so say so rather than pass.
        return ["this is a git checkout but git was not found, so the freeze tag cannot be checked"]
    out = []
    pinned = pinned_commit(root)
    if pinned is None:
        out.append(f"no recorded freeze commit in {os.path.relpath(PINNED, ROOT)}: record the commit tagged {tag} "
                   f"in the M5 close-out before any intervention run")
    elif r.stdout.strip() != pinned:
        out.append(f"the tag {tag} points at {r.stdout.strip()[:12]}, not at the recorded freeze commit {pinned[:12]}: "
                   f"the tag has been moved")
    if d.returncode:
        return out + [f"git diff against {tag} failed: {d.stderr.strip()}"]
    return out + [f"{p} differs from the commit tagged {tag}" for p in d.stdout.split()]


def pinned_commit(root=ROOT):
    """The freeze commit recorded in the close-out, or None. Not a frozen file itself: it is written
    once, after the freeze commit exists and is tagged."""
    p = os.path.join(root, os.path.relpath(PINNED, ROOT))
    if not os.path.exists(p):
        return None
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#"):
            return line.split()[0]
    return None


def plan_differences():
    """Everything the intervention runner checks: the manifest, then the freeze commit."""
    return differences() + git_differences()


def write():
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Urban Mobility evaluation plan, frozen before any intervention run (DEC-036).\n")
        f.write("# SHA-256 after CRLF to LF normalisation. Verify: python replication/mobility_freeze.py\n")
        for p in FROZEN:
            f.write(f"{digest(p)}  {p}\n")


if __name__ == "__main__":
    if "--write" in sys.argv:
        write(); print(f"wrote {os.path.relpath(MANIFEST, ROOT)} ({len(FROZEN)} files)")
    d = differences()
    print("\n".join(d) if d else f"freeze verified: {len(FROZEN)} files match {os.path.relpath(MANIFEST, ROOT)}")
    sys.exit(1 if d else 0)
