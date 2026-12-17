"""H5 (M7, EVD-009): adding Urban Mobility needed no change to the shared core.

The shared core is policy/, analytics/, dashboard/api_server.py and dashboard/app.py (DEC-003).
The commit that adds Urban Mobility is the one tagged `m5-freeze`; its parent is the last commit
without it. This test checks, with git:

  1. the parent has no Urban Mobility domain and the tagged commit adds it (so the base is right);
  2. the shared core is identical in the parent and the tagged commit (the H5 commit itself);
  3. the shared core is identical in the parent and the working tree now (nothing changed since,
     committed or not, through the results and the cross-domain checks).

The domain-literal half of H5 is tests/test_core_domain_free.py.

Outside a git checkout (an unpacked release archive) the history is not available: the test says so
and passes, unless REQUIRE_GIT=1 is set, as it is in CI, where a missing history or tag is a failure.
CI checks out with full history and tags (fetch-depth: 0) so the tag is present.

Run from the repository root:  python tests/test_h5_core_unchanged.py"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE = ["policy", "analytics", "dashboard/api_server.py", "dashboard/app.py"]
DOMAIN = "domains/urban_mobility.py"
TAG = "m5-freeze"
REQUIRE = os.environ.get("REQUIRE_GIT") == "1"


def git(*a, root=ROOT):
    return subprocess.run(["git", "-C", root, *a], capture_output=True, text=True)


def core_changes(base, head=None, root=ROOT):
    """Files of the shared core that differ between base and head (head None = the working tree)."""
    args = ["diff", "--name-only", base] + ([head] if head else []) + ["--", *CORE]
    r = git(*args, root=root)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return r.stdout.split()


def exists_at(rev, path, root=ROOT):
    return git("cat-file", "-e", f"{rev}:{path}", root=root).returncode == 0


def main():
    res = []
    def check(n, c, d=""):
        res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

    has_git = os.path.isdir(os.path.join(ROOT, ".git"))
    tag_ok = has_git and git("rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}^{{commit}}").returncode == 0
    if not tag_ok:
        why = "not a git checkout" if not has_git else f"no tag {TAG} in this checkout"
        if REQUIRE:
            check(f"history available for the H5 check ({why})", False)
        else:
            print(f"SKIP the H5 history check: {why} (set REQUIRE_GIT=1 to make this a failure)")
        print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)

    base = f"{TAG}^1"
    check(f"the parent of {TAG} has no Urban Mobility domain, and {TAG} adds it",
          not exists_at(base, DOMAIN) and exists_at(TAG, DOMAIN))
    d1 = core_changes(base, TAG)
    check(f"the shared core is identical before and after the commit that adds Urban Mobility ({base} to {TAG})",
          d1 == [], ", ".join(d1))
    d2 = core_changes(base)
    check("the shared core is still identical now, committed or not", d2 == [], ", ".join(d2))
    n = sum(len(git("ls-tree", "-r", "--name-only", TAG, "--", p).stdout.split()) for p in CORE)
    check(f"the comparison covers the core ({n} files at {TAG})", n >= 5, str(n))
    print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)


if __name__ == "__main__":
    main()
