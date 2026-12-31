#!/bin/bash
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
python=$root/.venv/bin/python
stamp=$root/.venv/installed

find_python() {
  local candidate
  for candidate in python3.13 python3.12 python3.14 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; sys.exit(not (3, 12) <= sys.version_info[:2] <= (3, 14))' 2>/dev/null; then
      echo "$candidate"
      return
    fi
  done
  echo "VoiceNotes needs Python 3.12, 3.13 or 3.14. On a Mac: brew install python@3.13" >&2
  exit 1
}

wanted="$root $(cksum <"$root/pyproject.toml")"

if [ ! -f "$stamp" ] || [ "$(cat "$stamp")" != "$wanted" ]; then
  if ! "$python" -m pip --version >/dev/null 2>&1; then
    system_python=$(find_python)
    "$system_python" -m venv --clear "$root/.venv"
  fi
  echo "Installing about 800 MB of packages. This takes a few minutes and happens only once."
  "$python" -m pip install --quiet --disable-pip-version-check -e "${root}[insights]"
  echo "$wanted" >"$stamp"
fi

if [ $# -eq 0 ]; then
  set -- serve
fi
export VOICENOTES_COMMAND=$0
exec "$python" -m voicenotes "$@"
