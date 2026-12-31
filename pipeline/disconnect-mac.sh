#!/bin/bash
# Stops this Mac building an app, and removes its runner. Do this before making an app public, or when retiring it.
# Usage: pipeline/disconnect-mac.sh owner/repo
set -euo pipefail
repo=${1:?Usage: disconnect-mac.sh owner/repo}

folder="$HOME/actions-runner/${repo#*/}"
if [ ! -e "$folder/.runner" ]; then
  echo "This Mac isn't connected to $repo."
  exit 0
fi
if pgrep -f "$folder/bin/Runner.Worker" >/dev/null; then
  echo "It's building something right now. Try again when it finishes." >&2
  exit 1
fi

token=$(gh api --method POST "repos/$repo/actions/runners/remove-token" --jq .token)
unset GH_TOKEN GITHUB_TOKEN
cd "$folder"
./svc.sh stop
./svc.sh uninstall
./config.sh remove --token "$token"
cd "$HOME"
rm -rf "$folder"
echo "Disconnected from $repo."
