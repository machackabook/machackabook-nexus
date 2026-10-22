# ADAM Remedy Card — CI STARTUP_FAILURE
TDOC: TDOC-GOD-NETWORK-20261022-0002-v1.0
Status: BLOCKED, no production verification.
Observed 2026-10-22 on GAIA Network Genesis PR #1.

## Evidence (not a fabricated test result)
GitHub Actions run 39737184707 returned: workflow name empty; path BuildFailed; conclusion startup_failure; jobs array empty. There is no first actionable Python/test step, because no job started.

## Differential diagnosis (do not assume a single cause)
1. Check the exact run and check-suite annotation outputs with `bash tools/diagnose_actions.sh 39737184707`.
2. Check whether the workflow file is registered on the event target/default branch and whether repository Actions are enabled.
3. Check GitHub-hosted workflow eligibility, billing/payment lock, runner restrictions and repository policies in GitHub settings. Pages publishing availability does NOT prove Actions is enabled.
4. Check a new **minimal** workflow only if registration/permission checks are inconclusive; do not change production CI randomly or repeatedly.
5. Contact GitHub Support with the run ID, check-suite ID and failed startup signature if zero-job runs persist after eligibility checks.

## Safe fallback while cloud proof gate is blocked
On the authorized local wired Linux/Crostini host, run:
```sh
python3 -m py_compile tools/gaia_net.py tools/fabricd.py tests/test_gaia_net.py tests/test_fabricd.py
python3 -m unittest discover -s tests -v
sh -n network/templates/r6080_phase1.sh
python3 tools/gaia_net.py pipeline
```
Local verification is evidence of the software executing on that host; it is NOT equivalent to CI, router configuration, or L5 production status.

## Promotion gate
Remain DRAFT until the tests actually execute and pass, physical direct-wire identity and firewall traversal are checked, a rollback is demonstrated, and an independently verified receipt is attached. No autonomous firmware/router reset.
