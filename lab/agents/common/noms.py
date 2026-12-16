"""Names of the lab's host resources (VM, networks, images, config directory).

A new lab is named "unforest". A lab built before the rename keeps its own prefix through, in order:
the UNFOREST_PREFIX environment variable, then a one-line lab/.prefix file (not versioned), then "unforest".
"""

import os
from pathlib import Path
import re

LAB = Path(__file__).resolve().parents[2]


def prefix():
    value = os.environ.get("UNFOREST_PREFIX", "").strip()
    if not value:
        try:
            value = (LAB / ".prefix").read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
    value = value or "unforest"
    if not re.fullmatch(r"[a-z][a-z0-9]{1,15}", value):
        raise ValueError(f"Invalid lab prefix: {value!r}")
    return value


PREFIX = prefix()
VM = f"{PREFIX}-dc01"
NETWORK = f"{PREFIX}-src"
BRIDGE = f"virbr-{PREFIX}-src"
IMAGE_DC = f"{PREFIX}/samba-dc"
IMAGE_FICHIERS = f"{PREFIX}/samba-fichiers"
IMAGE_POSTE = f"{PREFIX}/poste-test"
CONFIG = Path.home() / ".config" / PREFIX
