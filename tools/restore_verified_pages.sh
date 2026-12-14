#!/usr/bin/env bash
# Restore the deployed artifact, not the most recent successful build.
set -euo pipefail
for dep in $(gh api "repos/$GH_REPO/deployments?environment=github-pages&per_page=25" --jq '.[].id'); do
  url=$(gh api "repos/$GH_REPO/deployments/$dep/statuses" --jq '.[0]|select(.state=="success")|.log_url')
  if [[ "$url" =~ /actions/runs/([0-9]+) ]]; then source_run=${BASH_REMATCH[1]}; break; fi
done
test -n "${source_run:-}"
gh run download "$source_run" -n github-pages -D "$RUNNER_TEMP/current"
mkdir site
tar xf "$RUNNER_TEMP/current/artifact.tar" -C site
base=$(gh api "repos/$GH_REPO/pages" --jq .html_url)
for name in latest.json paper-history.json month-shadow-data.json refresh-status.json selective-forward.json; do
  curl -fsSL --retry 3 "${base%/}/$name?compare=$GITHUB_RUN_ID" | cmp - "site/$name"
done
