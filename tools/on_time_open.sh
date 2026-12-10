#!/usr/bin/env bash
# Optional independent Linux timer entrypoint. It is NOT installed by a Pages deploy.
# Requires: dedicated verified data-branch checkout, vault key and authenticated git.
# Capture first into a durable local spool. Network/git delays cannot shift the price slot.
set -euo pipefail
action=${1:?open-day/open-night or sync}
case "$action" in open-day|open-night|sync) ;; *) exit 2;; esac
repo=$(cd "$(dirname "$0")/.." && pwd)
: "${OPEN_SPOOL:?dedicated private directory}" "${MONTH_DATA_CHECKOUT:?dedicated data-branch checkout}" "${MONTH_VAULT_KEY:?required}"
umask 077
mkdir -p "$OPEN_SPOOL"
stamp=${2:-$(TZ=Asia/Shanghai date +%F)}
[[ "$stamp" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]
if [[ "$action" == sync ]]; then
  slot=${3:?which original slot}
  [[ "$slot" == open-day || "$slot" == open-night ]]
else
  slot=$action
fi
batch="$OPEN_SPOOL/$stamp-$slot"
mkdir -p "$batch"
exec 8>"$batch/slot.lock"; flock -n 8 || exit 1
rc=0
if [[ "$action" != sync ]]; then
  # No push, fetch, GitHub runner queue, vault unpack, or checkout before this capture.
  MONTH_SHADOW_EVIDENCE="$batch/evidence" python3 "$repo/month_cloud.py" "$slot" "$batch" --expected-day "$stamp" || rc=$?
fi
if [[ ! -d "$batch/evidence/opening" ]]; then
  [[ "$action" != sync ]] || exit 1
  exit "$rc"
fi
# Serialize publication on this host, not acquisition of the next slot.
exec 9>"$OPEN_SPOOL/publish.lock"; flock -w 120 9
store=$(cd "$MONTH_DATA_CHECKOUT" && pwd)
[[ "$(git -C "$store" branch --show-current)" == codex/month-shadow-data ]]
[[ "$(git -C "$store" remote get-url origin)" =~ ^(https://github.com/|git@github.com:)Sukima17/metals-momentum-monitor(\.git)?$ ]]
git -C "$store" diff --cached --quiet || { echo "Data checkout has staged changes; retained spool"; exit 1; }
git -C "$store" diff --quiet || { echo "Tracked data has local edits; retained spool"; exit 1; }
git -C "$store" pull --ff-only
# Never publish a pre-existing local account commit. Retry only our own added ciphertexts.
up=refs/remotes/origin/codex/month-shadow-data
git -C "$store" merge-base --is-ancestor "$up" HEAD
while IFS= read -r line; do
  [[ "$line" =~ ^A[[:space:]]vault/evidence/opening/[0-9-]+/[A-Z]+-[0-9]+\.json\.bin$ ]] || { echo "Unrelated unpublished changes; retained spool"; exit 1; }
done < <(git -C "$store" diff --name-status "$up" HEAD)
node "$repo/tools/month_vault.cjs" unpack "$store"
python3 "$repo/tools/merge_open_spool.py" "$batch/evidence/opening" "$store/evidence/opening" "$stamp" "$slot"
node "$repo/tools/month_vault.cjs" pack "$store"
git -C "$store" add -- vault/evidence/opening/
if ! git -C "$store" diff --cached --quiet; then
  git -C "$store" -c user.name=opening-collector -c user.email=opening-collector@users.noreply.github.com commit -m "Archive contemporaneous opening quotes $stamp $slot"
fi
git -C "$store" push origin HEAD:refs/heads/codex/month-shadow-data
# A partial capture must still alarm even after the valid subset has been preserved.
exit "$rc"
