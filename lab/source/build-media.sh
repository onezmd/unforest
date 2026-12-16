#!/usr/bin/env bash
set -euo pipefail

src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$src/../noms.sh"
iso="$src/../$UNFOREST_PREFIX-seed.iso"
umask 077
export LC_ALL=C

fail() { printf '%s\n' "$*" >&2; exit 1; }
password=${LAB_ADMIN_PASSWORD:-}
if [[ ! $password =~ ^[[:graph:]]{12,127}$ || ! $password =~ [[:upper:]] ||
      ! $password =~ [[:lower:]] || ! $password =~ [[:digit:]] ||
      ! $password =~ [[:punct:]] || ${password,,} == *administrator* ]]; then
    fail 'Set LAB_ADMIN_PASSWORD to 12–127 printable ASCII characters without spaces, including upper/lower case, a digit and punctuation. Avoid the account name.'
fi
unset password
command -v python3 >/dev/null || fail 'Install python3.'
if command -v xorriso >/dev/null; then
    mkiso=(xorriso -as mkisofs)
elif command -v genisoimage >/dev/null; then
    mkiso=(genisoimage)
else
    fail 'Install xorriso or genisoimage.'
fi

stage=$(mktemp -d -- "$src/../.media.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir -- "$stage/files"
cp -- "$src/"{bootstrap,promote-dc,populate}.ps1 "$stage/files/"
python3 - "$src/autounattend.xml" "$stage/files/autounattend.xml" <<'PY'
import html
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

source, target = map(Path, sys.argv[1:])
xml = source.read_text(encoding="utf-8")
default_name = "Windows Server 2022 SERVERDATACENTERCORE"
name = os.environ.get("LAB_WINDOWS_IMAGE_NAME", default_name)
if not name.strip() or xml.count("__LAB_ADMIN_PASSWORD__") != 2:
    raise SystemExit("Invalid WIM image name or missing password markers")
xml = xml.replace(f">{default_name}<", f">{html.escape(name)}<", 1)
xml = xml.replace("__LAB_ADMIN_PASSWORD__", html.escape(os.environ["LAB_ADMIN_PASSWORD"]))
try:
    ET.fromstring(xml)
except ET.ParseError:
    raise SystemExit("Rendered answer file is invalid XML") from None
target.write_text(xml, encoding="utf-8")
PY
unset LAB_ADMIN_PASSWORD
"${mkiso[@]}" -quiet -iso-level 3 -J -joliet-long -r -V N9LA_SEED -o "$stage/seed.iso" "$stage/files"
chmod 600 -- "$stage/seed.iso"
mv -fT -- "$stage/seed.iso" "$iso"
printf 'Built %s (contains the lab Administrator password).\n' "$iso"
