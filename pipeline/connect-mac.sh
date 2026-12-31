#!/bin/bash
# Connects this Mac to a private app repo, so its builds run here for free.
# Usage: pipeline/connect-mac.sh owner/repo [--with-login]
#
# --with-login lets the repo's jobs use this Mac's own `gh` login. Only the repo that makes other repos needs that.
# Without it, macOS keeps the login out of the runner's reach.
set -euo pipefail
repo=${1:?Usage: connect-mac.sh owner/repo}

if [ "$(gh repo view "$repo" --json visibility --jq .visibility)" = PUBLIC ]; then
  echo "$repo is public. Anyone could run code on this Mac through a pull request, so it uses GitHub's Macs instead." >&2
  exit 1
fi

# The runner keeps the PATH it's set up with. A plain one avoids picking up tools bundled inside other apps.
export PATH=/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
for tool in git node npx gh python3 xcodegen xcodebuild; do
  command -v "$tool" >/dev/null || { echo "Install $tool first." >&2; exit 1; }
done

"$(dirname "$0")/install-watchdog.sh"

folder="$HOME/actions-runner/${repo#*/}"
if [ -e "$folder/.runner" ]; then
  echo "This Mac is already connected to $repo ($folder)."
  exit 0
fi
mkdir -p "$folder"
cd "$folder"

version=$(gh api repos/actions/runner/releases/latest --jq '.tag_name | ltrimstr("v")')
file="actions-runner-osx-arm64-$version.tar.gz"
expected=$(gh api repos/actions/runner/releases/latest --jq .body |
  sed -n 's/.*BEGIN SHA osx-arm64 -->\([a-f0-9]\{64\}\).*/\1/p')
curl -fsSL -o "$file" "https://github.com/actions/runner/releases/download/v$version/$file"
echo "$expected  $file" | shasum -a 256 --check --quiet
tar xzf "$file"
rm "$file"

token=$(gh api --method POST "repos/$repo/actions/runners/registration-token" --jq .token)
unset GH_TOKEN GITHUB_TOKEN
./config.sh --unattended --url "https://github.com/$repo" --token "$token" --labels ios-factory --name "$(scutil --get LocalHostName)"
./svc.sh install
if [ "${2:-}" = --with-login ]; then
  # Its own security session is what hides the keychain from the runner.
  /usr/libexec/PlistBuddy -c "Delete :SessionCreate" "$(cat .service)"
fi
./svc.sh start
echo "Connected. Builds wait in line while this Mac is asleep."
