#!/usr/bin/env bash
# Read-only GitHub Actions startup-failure investigation. Does not alter GitHub records.
set -euo pipefail
REPO='machackabook/machackabook-nexus'
RUN_ID="${1:-39737184707}"
case "$RUN_ID" in *[!0-9]*|'') echo "Run ID must be numeric" >&2; exit 2;; esac
command -v gh >/dev/null 2>&1 || { echo "Install/login to GitHub CLI for read-only diagnosis" >&2; exit 3; }
mkdir -p network/build
chmod 700 network/build
OUT="network/build/github-actions-${RUN_ID}.json"
gh api "repos/$REPO/actions/runs/$RUN_ID" \
  --jq '{id,name,path,event,head_sha,workflow_id,check_suite_id,status,conclusion,jobs_url,html_url}' \
  | tee "$OUT"
suite_id="$(gh api "repos/$REPO/actions/runs/$RUN_ID" --jq '.check_suite_id // empty')"
if [[ -n "$suite_id" ]]; then
  echo "=== CHECK RUNS / ANNOTATION COUNTS ==="
  if ! gh api --paginate "repos/$REPO/check-suites/$suite_id/check-runs?filter=all&per_page=100" \
    --jq '.check_runs[] | {id,name,conclusion,annotations_count,title:.output.title,summary:.output.summary}'; then
    echo "CHECK_ACCESS_UNAVAILABLE: do not infer absence of diagnostics"
  fi
fi
echo "=== GITHUB ACTIONS JOBS ==="
gh api "repos/$REPO/actions/runs/$RUN_ID/jobs" \
  --jq '{total_count,jobs:[.jobs[]|{id,name,status,conclusion}]}'
echo "Local evidence saved: $OUT (do not git-add this file)"
