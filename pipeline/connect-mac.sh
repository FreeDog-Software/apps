#!/bin/bash
# Connects this Mac to the organization, so every private app can build on it for free.
# Usage: pipeline/connect-mac.sh [how many apps can build at once, 3 if left out]
#
# Also adds one separate runner for the factory repo. It can use this Mac's own `gh` login, which it needs to make repos.
# macOS keeps that login out of reach of the runners that build apps. Needs `gh` to be signed in with admin:org.
set -euo pipefail
org=FreeDog-Software
slots=${1:-3}

# The runner keeps the PATH it's set up with. A plain one avoids picking up tools bundled inside other apps.
export PATH=/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
for tool in git node npx gh python3 xcodegen xcodebuild; do
  command -v "$tool" >/dev/null || { echo "Install $tool first." >&2; exit 1; }
done
cd "$(dirname "$0")"
./install-watchdog.sh

version=$(gh api repos/actions/runner/releases/latest --jq '.tag_name | ltrimstr("v")')
file="actions-runner-osx-arm64-$version.tar.gz"
expected=$(gh api repos/actions/runner/releases/latest --jq .body |
  sed -n 's/.*BEGIN SHA osx-arm64 -->\([a-f0-9]\{64\}\).*/\1/p')
download=$(mktemp -d)
trap 'rm -rf "$download"' EXIT

# add <folder> <orgs/x or repos/x/y> <label> [login]
add() {
  local folder="$HOME/actions-runner/$1" target=$2 label=$3 token
  if [ -e "$folder/.runner" ]; then
    echo "$1 is already connected."
    return
  fi
  if [ ! -e "$download/$file" ]; then
    curl -fsSL -o "$download/$file" "https://github.com/actions/runner/releases/download/v$version/$file"
    (cd "$download" && echo "$expected  $file" | shasum -a 256 --check --quiet)
  fi
  mkdir -p "$folder"
  tar xzf "$download/$file" -C "$folder"
  token=$(gh api --method POST "$target/actions/runners/registration-token" --jq .token)
  (
    cd "$folder"
    unset GH_TOKEN GITHUB_TOKEN
    ./config.sh --unattended --url "https://github.com/${target#*/}" --token "$token" \
      --name "$(scutil --get LocalHostName)-$1" --labels "$label"
    ./svc.sh install
    if [ "${4:-}" = login ]; then
      # Its own security session is what hides the keychain from a runner.
      /usr/libexec/PlistBuddy -c "Delete :SessionCreate" "$(cat .service)"
    fi
    ./svc.sh start
  ) >"$download/log" 2>&1 || { cat "$download/log" >&2; exit 1; }
  echo "$1 is connected."
}

for ((i = 1; i <= slots; i++)); do add "apps-$i" "orgs/$org" ios-factory; done
add factory "repos/$org/factory" factory-login login
echo "Builds wait in line while this Mac is asleep."
