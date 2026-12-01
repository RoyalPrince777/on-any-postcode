#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
base=http://127.0.0.1:5000
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
check() {
  local path="$1" expected="$2" code
  code="$(curl --silent --show-error --max-time 15 --output /dev/null --dump-header "$tmp" --write-out '%{http_code}' "$base$path")"
  printf '%s HTTP %s\n' "$path" "$code"
  [[ "$code" == "$expected" ]]
}
check /world 200
check /settings 302
grep -Eiq '^location: /enter-my-world\?next=/my-world/settings[[:space:]]*$' "$tmp"
check /mission/ollama 302
grep -Eiq '^location: /enter-my-world\?next=/mission/ollama[[:space:]]*$' "$tmp"
printf 'Route checks passed; authenticated functionality and running revision remain unverified.\n'
