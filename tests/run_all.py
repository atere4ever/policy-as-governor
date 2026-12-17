"""Run every test script. From the repository root:  python tests/run_all.py"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
tests = ["test_policy_events.py", "test_policy_v2.py", "test_policy_reference.py", "test_api.py",
         "test_analytics_v2.py", "test_analytics_reference.py", "test_dashboard.py", "test_shiny_dashboard.py", "test_core_domain_free.py", "test_h5_core_unchanged.py", "test_h5_selftest.py", "test_mobility.py", "test_mobility_live_override.py", "test_registers.py", "test_output_equivalence_helpers.py", "test_reproducibility.py", "test_paper_numbers.py"]
failed = []
for t in tests:
    print(f"\n=== {t} ===", flush=True)
    if subprocess.call([sys.executable, os.path.join(HERE, t)]) != 0:
        failed.append(t)
print("\nALL PASSED" if not failed else f"\nFAILED: {failed}")
sys.exit(1 if failed else 0)
