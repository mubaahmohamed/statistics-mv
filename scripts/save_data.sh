#!/usr/bin/env bash
# Saves a workflow's data to main together with the permanent IDs of any new series and the revision history, in one
# push, so the site build (which fails while a series has no permanent ID) never sees unnumbered series.
#
#   scripts/save_data.sh "commit message" PATH...          used by sync-mma.yml, sync-yearbook.yml, import-data.yml
#   scripts/save_data.sh --no-ids "commit message" PATH...  data only (e.g. an import's error list)
#   scripts/save_data.sh --ids-only                         numbering and history only (assign-ids.yml)
#
# 1. commits PATH... ("commit message")
# 2. replays it on the latest main, then gives new series their IDs and records revisions on top of that
#    (scripts/build_db.py and scripts/warehouse/build.py with --assign-ids, scripts/warehouse/history.py) as a second
#    commit, "IDs and revision history updated"
# 3. pushes both. If another workflow pushed first, the ID commit is dropped and made again on the newer main, so
#    two workflows can never hand out the same ID.
# If numbering fails, the data is pushed anyway and the script exits 1 (the "Assign series IDs" workflow then tries
# again after the next sync, or by hand).
set -uo pipefail
ids=true data=true
if [ "${1:-}" = "--no-ids" ]; then ids=false; shift; fi
if [ "${1:-}" = "--ids-only" ]; then data=false; shift; fi

git config user.name  "statistics-mv-bot"
git config user.email "actions@users.noreply.github.com"
if $data; then
  msg=$1; shift
  git add -A -- "$@"
  if git diff --cached --quiet; then echo "Nothing to save"; exit 0; fi
  git commit -q -m "$msg"
fi
$ids && pip install -q duckdb

for i in 1 2 3 4 5; do
  git pull -q --rebase --autostash origin main || { git rebase --abort; sleep $((i*10)); continue; }
  numbered=false failed=false
  if $ids; then
    if python3 scripts/build_db.py --out /tmp/db --assign-ids >/dev/null &&
       python3 scripts/warehouse/build.py --rebuild --assign-ids &&
       python3 scripts/warehouse/history.py; then
      git add public/data/ids.json public/data/ids_source.json public/data/history
      if ! git diff --cached --quiet; then git commit -q -m "IDs and revision history updated"; numbered=true; fi
    else
      echo "::warning::Numbering new series failed; the data is saved without it"
      git checkout -q -- public/data/ids.json public/data/ids_source.json public/data/history 2>/dev/null
      git clean -qfd -- public/data/history
      failed=true
    fi
  fi
  if ! $data && ! $numbered; then echo "No new series and no revisions"; $failed && exit 1; exit 0; fi
  if git push -q origin HEAD:main; then
    $failed && exit 1
    exit 0
  fi
  $numbered && git reset -q --hard HEAD~1                   # made again on the newer main
  echo "Push rejected, retrying in $((i*10))s"; sleep $((i*10))
done
exit 1
