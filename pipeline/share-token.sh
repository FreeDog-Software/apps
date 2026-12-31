#!/bin/bash
# Gives repos the Copilot-only token, so their builds use the owner's Copilot seat. An organization on the free plan
# can't share one secret with all its private repos, so each has a copy.
#
# Usage: pipeline/share-token.sh owner/repo   one repo
#        pipeline/share-token.sh --all        every app, for when the token has been renewed
#
# The token comes from $COPILOT_TOKEN, or from this Mac's keychain. To save a new one there:
#        security add-generic-password -U -a kmz42 -s factory-copilot-token -w
set -euo pipefail
org=FreeDog-Software

if [ "${1:?Usage: share-token.sh owner/repo, or --all}" = --all ]; then
  repos=$(gh repo list "$org" --topic ios-factory --no-archived --limit 1000 --json nameWithOwner --jq '.[].nameWithOwner')
  repos="$org/factory $repos"
else
  repos=$1
fi

token=${COPILOT_TOKEN:-$(security find-generic-password -s factory-copilot-token -w)}
for repo in $repos; do
  printf %s "$token" | gh secret set COPILOT_TOKEN --repo "$repo"
done
