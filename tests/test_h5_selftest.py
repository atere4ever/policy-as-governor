"""Self-test of the H5 history check (tests/test_h5_core_unchanged.py): it is run on small made-up git
repositories, one per case, so the check is shown to fail when it should and to pass when it should.
Needs git. Run from the repository root:  python tests/test_h5_selftest.py"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import test_h5_core_unchanged as h5

res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

def g(repo, *a):
    r = subprocess.run(["git", "-C", repo, "-c", "user.email=a@b", "-c", "user.name=x", *a], capture_output=True, text=True)
    assert r.returncode == 0, (a, r.stderr)

def write(repo, path, text="x = 1\n"):
    p = os.path.join(repo, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f: f.write(text)

CORE_FILES = ["policy/__init__.py", "policy/policy_layer.py", "analytics/__init__.py", "analytics/telemetry.py",
              "dashboard/api_server.py", "dashboard/app.py"]

def make(tmp, tag=True):
    repo = os.path.join(tmp, "r"); os.makedirs(repo)
    g(repo, "init", "-q"); g(repo, "config", "core.autocrlf", "false")
    for f in CORE_FILES: write(repo, f)
    g(repo, "add", "-A"); g(repo, "commit", "-qm", "before Urban Mobility")
    write(repo, h5.DOMAIN); write(repo, "docs/note.md", "m\n")
    g(repo, "add", "-A"); g(repo, "commit", "-qm", "adds Urban Mobility")
    if tag: g(repo, "tag", h5.TAG)
    write(repo, "docs/later.md", "l\n"); g(repo, "add", "-A"); g(repo, "commit", "-qm", "later")
    return repo

def outcome(repo, require=True):
    r, skipped = h5.check_repo(repo, require)
    return [ok for _, ok, _ in r], skipped

tmp = tempfile.mkdtemp(prefix="h5self_")
try:
    repo = make(tmp)
    oks, _ = outcome(repo)
    check("a clean history passes every check", oks and all(oks) and len(oks) == 4, str(oks))

    write(repo, "policy/policy_layer.py", "# edit\n")
    check("an uncommitted edit of a core file fails", not all(outcome(repo)[0])); g(repo, "checkout", "-q", "policy/policy_layer.py")

    write(repo, "policy/new_hook.py")
    check("a new untracked file in the core fails", not all(outcome(repo)[0])); os.remove(os.path.join(repo, "policy/new_hook.py"))

    write(repo, "analytics/extra.py"); g(repo, "add", "analytics/extra.py")
    check("a new staged file in the core fails", not all(outcome(repo)[0])); g(repo, "rm", "-q", "--cached", "-f", "analytics/extra.py")
    os.path.exists(os.path.join(repo, "analytics/extra.py")) and os.remove(os.path.join(repo, "analytics/extra.py"))

    os.remove(os.path.join(repo, "dashboard/app.py"))
    check("a deleted core file fails", not all(outcome(repo)[0])); g(repo, "checkout", "-q", "dashboard/app.py")

    write(repo, "docs/untracked.md")
    check("an untracked file outside the core does not fail", all(outcome(repo)[0])); os.remove(os.path.join(repo, "docs/untracked.md"))

    write(repo, "analytics/telemetry.py", "# fix\n"); g(repo, "commit", "-qam", "core fix after the freeze")
    check("a core edit committed after the freeze fails", not all(outcome(repo)[0]))
    g(repo, "tag", h5.RELEASE_TAG)
    write(repo, "analytics/telemetry.py", "# maintenance\n"); g(repo, "commit", "-qam", "fix after the release")
    check("once v2.0.0 is tagged, the comparison is with the tag, which already holds the earlier fix: fails",
          not all(outcome(repo)[0]))

    repo2 = make(os.path.join(tmp, "b") if os.makedirs(os.path.join(tmp, "b")) is None else tmp)
    g(repo2, "tag", h5.RELEASE_TAG)
    write(repo2, "policy/policy_layer.py", "# fix after the release\n"); g(repo2, "commit", "-qam", "maintenance")
    check("a core fix made after a clean v2.0.0 does not fail H5 for the release", all(outcome(repo2)[0]))

    repo3 = make(os.path.join(tmp, "c") if os.makedirs(os.path.join(tmp, "c")) is None else tmp, tag=False)
    oks, skipped = outcome(repo3, require=False)
    check("no m5-freeze tag skips without REQUIRE_GIT", skipped is not None and oks == [])
    oks, skipped = outcome(repo3, require=True)
    check("no m5-freeze tag fails with REQUIRE_GIT", oks == [False])

    wt = os.path.join(tmp, "wt")
    g(repo2, "worktree", "add", "-q", wt, "HEAD")
    check("a git worktree (its .git is a file) is a checkout and passes", os.path.isfile(os.path.join(wt, ".git"))
          and outcome(wt)[0] and all(outcome(wt)[0]))

    plain = os.path.join(tmp, "plain"); os.makedirs(plain); write(plain, "policy/__init__.py")
    oks, skipped = outcome(plain, require=False)
    check("outside git the check skips; with REQUIRE_GIT it fails",
          skipped is not None and outcome(plain, True)[0] == [False])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
