#!/usr/bin/env bash
# Install the system unit that brings the lab back after a reboot (runs demarrer-labo.sh as the current user).
# Undo: sudo systemctl disable --now unforest-labo.service && sudo rm /etc/systemd/system/unforest-labo.service
set -euo pipefail
lab=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
user=$(id -un)
[[ $user != root ]] || { echo "Run as the lab operator, not root (sudo -n must work)." >&2; exit 1; }
sudo -n true || { echo "Refresh sudo first (sudo -v)." >&2; exit 1; }
sudo -n tee /etc/systemd/system/unforest-labo.service >/dev/null <<UNIT
[Unit]
Description=unforest lab: start dc02, fichiers and poste-test after boot (DC01 stays off once retired)
Wants=network-online.target
After=network-online.target libvirtd.service podman.socket

[Service]
Type=oneshot
User=$user
# SELinux forbids init from executing scripts in a home directory: run them through bash.
ExecStart=/bin/bash $lab/demarrer-labo.sh
RemainAfterExit=yes
TimeoutStartSec=15min

[Install]
WantedBy=multi-user.target
UNIT
sudo -n systemctl daemon-reload
sudo -n systemctl enable unforest-labo.service
echo "unforest-labo.service enabled (lab: $lab, user: $user)."
