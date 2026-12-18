#!/usr/bin/env bash
# Copy only the committed branch, without credentials, caches or local signing keys.
set -euo pipefail
cd "$(dirname "$0")"
host=${1:-king@king-optiplex3070}
[[ $host =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.@-]*$ ]] || exit 2
git diff --quiet HEAD -- || { echo 'Commit local changes before deployment.'; exit 1; }
ssh -t "$host" 'set -e; head -n 4 /etc/os-release; cat /sys/class/dmi/id/product_name; uname -m; command -v git || sudo apt-get install --no-install-recommends git; command -v google-chrome || command -v chromium || command -v chromium-browser || echo "Browser required"'
git bundle create - main | ssh "$host" 'set -eu
umask 077
bundle=$(mktemp)
trap "rm -f -- \"$bundle\"" EXIT
cat > "$bundle"
cd "$HOME"
if [ -d pebble-display/.git ]; then
    cd pebble-display
    test "$(git branch --show-current)" = main && test -z "$(git status --porcelain)" || { echo "Remote checkout has changes or is not on main. Stopping."; exit 1; }
    git fetch "$bundle" main
    git merge --ff-only FETCH_HEAD
    test "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)"
else
    git clone -b main "$bundle" pebble-display
    cd pebble-display
    git remote remove origin
fi
git log -1 --oneline'
ssh -t "$host" 'cd ~/pebble-display && ./install.sh'
