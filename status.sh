#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$root"
printf 'Checkout: %s\n' "$root"
git rev-parse HEAD
git status --short
printf 'Running revision: UNVERIFIED (checkout SHA is not process evidence)\n'
bash "$root/health.sh"
