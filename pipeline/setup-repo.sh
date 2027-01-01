#!/bin/bash
# Prepares an app repo for the factory. Safe to run again.
# Usage: pipeline/setup-repo.sh owner/repo
set -euo pipefail
repo=${1:?Usage: setup-repo.sh owner/repo}

gh label create accepted --repo "$repo" --color 1A7F37 --description "Build this" --force
gh label create building --repo "$repo" --color BF8700 --description "The factory is working on it" --force
gh label create needs-you --repo "$repo" --color CF222E --description "Waiting for a decision from you" --force
gh label create polish --repo "$repo" --color 8250DF --description "Small things left for later" --force

# Lets the pipeline open and merge its own pull requests.
gh api --silent --method PUT "repos/$repo/actions/permissions/workflow" \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
gh repo edit "$repo" --enable-squash-merge --enable-merge-commit=false --enable-rebase-merge=false \
  --delete-branch-on-merge --add-topic ios-factory
"$(dirname "$0")/share-token.sh" "$repo"
echo "$repo is ready."
