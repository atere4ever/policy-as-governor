"""H5 (M7, EVD-009): adding Urban Mobility needed no change to the shared core.

The shared core is policy/, analytics/, dashboard/api_server.py and dashboard/app.py (DEC-003).
The commit that adds Urban Mobility is the one tagged `m5-freeze`; its parent is the last commit
without it. This test checks, with git:

  1. the parent has no Urban Mobility domain and the tagged commit adds it (so the base is right);
  2. the shared core is identical in the parent and the tagged commit (the H5 commit itself);
  3. the shared core has not drifted since: identical in the parent and the working tree (committed,
     staged, edited or deleted), with no new untracked file in it. Once the release tag `v2.0.0`
     exists, the comparison is with that tag instead, so a later maintenance fix to the core does not
     fail H5 for the release; before the release a core change fails here, and the answer is a
     recorded decision, not a quiet edit (DEC-043).

The domain-literal half of H5 is tests/test_core_domain_free.py.

Outside a git checkout (an unpacked release archive) the history is not available: the test says so
and passes, unless REQUIRE_GIT=1 is set, as it is in CI, where a missing history or tag is a failure.
CI checks out with full history and tags (fetch-depth: 0) so the tags are present.
A git worktree counts as a checkout (its `.git` is a file).

check_repo() takes the repository root so tests/test_h5_selftest.py can run it on small made-up
repositories. Run from the repository root:  python tests/test_h5_core_unchanged.py"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE = ["policy", "analytics", "dashboard/api_server.py", "dashboard/app.py"]
DOMAIN = "domains/urban_mobility.py"
TAG = "m5-freeze"
RELEASE_TAG = "v2.0.0"


def git(*a, root=ROOT):
    return subprocess.run(["git", "-C", root, *a], capture_output=True, text=True)


def has_tag(tag, root=ROOT):
    return git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", root=root).returncode == 0


def core_changes(base, head=None, root=ROOT):
    """Files of the shared core that differ between base and head (head None = the working tree,
    which also reports new untracked files in the core, because `git diff` does not)."""
    args = ["diff", "--name-only", base] + ([head] if head else []) + ["--", *CORE]
    r = git(*args, root=root)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    out = set(r.stdout.split())
    if head is None:
        u = git("ls-files", "--others", "--exclude-standard", "--", *CORE, root=root)
        if u.returncode:
            raise RuntimeError(u.stderr.strip())
        out |= set(u.stdout.split())
    return sorted(out)


def exists_at(rev, path, root=ROOT):
    return git("cat-file", "-e", f"{rev}:{path}", root=root).returncode == 0


def check_repo(root=ROOT, require=False):
    """Returns (results, skipped_reason): results is a list of (name, ok, detail)."""
    res = []
    def check(n, c, d=""):
        res.append((n, bool(c), d))

    in_git = git("rev-parse", "--git-dir", root=root).returncode == 0
    if not in_git or not has_tag(TAG, root):
        why = "not a git checkout" if not in_git else f"no tag {TAG} in this checkout"
        if require:
            check(f"history available for the H5 check ({why})", False)
            return res, None
        return res, why

    base = f"{TAG}^1"
    check(f"the parent of {TAG} has no Urban Mobility domain, and {TAG} adds it",
          not exists_at(base, DOMAIN, root) and exists_at(TAG, DOMAIN, root))
    d1 = core_changes(base, TAG, root)
    check(f"the shared core is identical before and after the commit that adds Urban Mobility ({base} to {TAG})",
          d1 == [], ", ".join(d1))
    if has_tag(RELEASE_TAG, root):
        d2 = core_changes(base, RELEASE_TAG, root)
        check(f"the shared core is identical at the release {RELEASE_TAG} ({base} to {RELEASE_TAG})", d2 == [], ", ".join(d2))
    else:
        d2 = core_changes(base, None, root)
        check("the shared core is still identical now: committed, staged, edited, deleted or new and untracked",
              d2 == [], ", ".join(d2))
    n = sum(len(git("ls-tree", "-r", "--name-only", TAG, "--", p, root=root).stdout.split()) for p in CORE)
    check(f"the comparison covers the core ({n} files at {TAG})", n >= 5, str(n))
    return res, None


def main():
    res, skipped = check_repo(ROOT, os.environ.get("REQUIRE_GIT") == "1")
    if skipped:
        print(f"SKIP the H5 history check: {skipped} (set REQUIRE_GIT=1 to make this a failure)")
    for n, ok, d in res:
        print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if not ok and d else ""))
    print(f"\n{sum(ok for _, ok, _ in res)}/{len(res)} passed")
    sys.exit(0 if all(ok for _, ok, _ in res) else 1)


if __name__ == "__main__":
    main()
