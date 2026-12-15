#!/usr/bin/env bash
# A post-deployment browser check can fail after the new files are already live.
# Pin to the published audit, then authenticate it against this repo's deployment.
set -euo pipefail
base=$(gh api "repos/$GH_REPO/pages" --jq .html_url)
curl -fsSL --retry 3 "${base%/}/site-audit.json?compare=$GITHUB_RUN_ID" -o "$RUNNER_TEMP/live-audit.json"
source_run=$(jq -er '.release|select(type=="string" and test("^[0-9]+$"))' "$RUNNER_TEMP/live-audit.json")
confirmed=false
for dep in $(gh api "repos/$GH_REPO/deployments?environment=github-pages&per_page=25" --jq '.[].id'); do
  url=$(gh api "repos/$GH_REPO/deployments/$dep/statuses" --jq '.[0].log_url')
  if [[ "$url" == *"/actions/runs/$source_run/"* ]]; then confirmed=true; break; fi
done
test "$confirmed" = true
test "$(gh api "repos/$GH_REPO/actions/runs/$source_run" --jq .head_branch)" = main
gh run download "$source_run" -n github-pages -D "$RUNNER_TEMP/current"
mkdir site
tar xf "$RUNNER_TEMP/current/artifact.tar" -C site
cmp "$RUNNER_TEMP/live-audit.json" site/site-audit.json
for name in latest.json paper-history.json month-shadow-data.json refresh-status.json selective-forward.json; do
  curl -fsSL --retry 3 "${base%/}/$name?compare=$GITHUB_RUN_ID" | cmp - "site/$name"
done
