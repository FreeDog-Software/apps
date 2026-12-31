#!/bin/bash
# Removes this Mac's runners, so nothing builds here any more. connect-mac.sh brings them back.
# Usage: pipeline/disconnect-mac.sh
set -euo pipefail

if pgrep -f "$HOME/actions-runner/.*/bin/Runner.Worker" >/dev/null; then
  echo "Something is building right now. Try again when it finishes." >&2
  exit 1
fi
for settings in "$HOME"/actions-runner/*/.runner; do
  [ -e "$settings" ] || { echo "This Mac isn't connected."; exit 0; }
  folder=$(dirname "$settings")
  path=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8-sig"))["gitHubUrl"].split("github.com/")[1])' "$settings")
  case $path in */*) target="repos/$path" ;; *) target="orgs/$path" ;; esac
  token=$(gh api --method POST "$target/actions/runners/remove-token" --jq .token)
  (
    cd "$folder"
    unset GH_TOKEN GITHUB_TOKEN
    ./svc.sh stop
    ./svc.sh uninstall
    ./config.sh remove --token "$token"
  ) >/dev/null
  rm -rf "$folder"
  echo "Removed $(basename "$folder")."
done
