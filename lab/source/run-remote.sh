#!/usr/bin/env bash
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
(( $# == 1 )) && [[ -f $1 && -r $1 && $1 == *.ps1 ]] || fail 'Usage: run-remote.sh <file.ps1>'
lab=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
python="$lab/.venv/bin/python"
[[ -x $python ]] || fail "Create the lab venv with 'python3 -m venv lab/.venv && lab/.venv/bin/pip install pywinrm'."
exec "$python" "$lab/source/winrm_run.py" "$@"
