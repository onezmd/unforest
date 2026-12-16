#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

fail() { printf '%s\n' "$*" >&2; exit 1; }
force=false
case ${1:-} in
    '') ;;
    --force) force=true ;;
    *) fail 'Usage: create-vm.sh [--force]' ;;
esac
(( $# <= 1 )) || fail 'Usage: create-vm.sh [--force]'

src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$src/../noms.sh"
vm=$LAB_VM
net=$LAB_NET
storage=/srv/labo
disk="$storage/$vm.qcow2"
seed="$storage/$UNFOREST_PREFIX-seed.iso"
media="$src/../$UNFOREST_PREFIX-seed.iso"
windows=${LAB_WINDOWS_ISO:-/srv/donnees/iso/SERVER_EVAL_x64FRE_en-us.iso}
size=${LAB_DISK_GIB:-12}
virsh=(virsh -c qemu:///system)
[[ $size =~ ^[1-9][0-9]{0,2}$ ]] || fail 'LAB_DISK_GIB must be a positive number of GiB.'
[[ $windows == /* && $windows != *,* && -r $windows && -f $windows ]] || fail "Cannot read Windows ISO at $windows. Use an absolute path without commas."
[[ -f $media && -r $media ]] || fail 'Run build-media.sh first.'
mountpoint -q "$storage" || fail "Mount the lab volume at $storage first."
[[ -c /dev/kvm ]] || fail 'KVM is unavailable.'
for cmd in virsh virt-install qemu-img python3 sudo; do
    command -v "$cmd" >/dev/null || fail "Missing command: $cmd"
done
exec 9< "$storage"
flock -n 9 || fail "Another lab VM creation is already using $storage."
"${virsh[@]}" uri >/dev/null
exists=false
if state=$("${virsh[@]}" domstate "$vm" 2>/dev/null); then
    exists=true
    "$force" || fail "$vm already exists. Use --force to destroy and reinstall the lab VM."
    if ! "${virsh[@]}" domblklist "$vm" --inactive --details | awk -v file="$disk" '
        $2 == "disk" { disks++; if ($4 == file) matching++ }
        END { exit !(disks == 1 && matching == 1) }'; then
        fail "Existing VM does not have the expected lab disk: $disk"
    fi
fi
[[ ! -L $disk && ! -L $seed ]] || fail 'Refusing to overwrite a symlink under /srv/labo.'
[[ ! -e $disk || -f $disk ]] || fail "Unexpected disk path: $disk"
[[ ! -e $seed || -f $seed ]] || fail "Unexpected seed path: $seed"
if [[ -e $disk || -e $seed ]]; then
    "$force" || fail 'Leftover lab disk or seed ISO exists. Use --force to recreate the lab.'
fi
sudo -n true || fail 'Refresh your sudo credentials with sudo -v before running this script.'

if ! "${virsh[@]}" net-info "$net" >/dev/null 2>&1; then
    "${virsh[@]}" net-define /dev/stdin <<XML
<network>
  <name>$net</name>
  <bridge name="$LAB_BRIDGE"/>
  <dns enable="no"/>
  <ip address="10.50.0.1" netmask="255.255.255.0"/>
</network>
XML
fi
if ! "${virsh[@]}" net-dumpxml "$net" | python3 -c '
import sys
from xml.etree import ElementTree as ET

net = ET.parse(sys.stdin).getroot()
forward = net.find("forward")
dns = net.find("dns")
ips = net.findall("ip")
isolated = forward is None or forward.get("mode") == "none"
valid = (isolated and dns is not None and dns.get("enable") == "no" and len(ips) == 1
         and ips[0].get("address") == "10.50.0.1" and ips[0].find("dhcp") is None
         and (ips[0].get("netmask") == "255.255.255.0" or ips[0].get("prefix") == "24"))
sys.exit(0 if valid else 1)
'; then
    fail "Existing $net does not match the isolated lab network configuration."
fi
if ! "${virsh[@]}" net-info "$net" | awk '$1 == "Active:" && $2 == "yes" { active=1 } END { exit !active }'; then
    "${virsh[@]}" net-start "$net"
fi
"${virsh[@]}" net-autostart "$net"

sudo -n semanage fcontext -a -t virt_image_t '/srv/labo(/.*)?' ||
    sudo -n semanage fcontext -m -t virt_image_t '/srv/labo(/.*)?'
if "$exists"; then
    if [[ $state != 'shut off' ]]; then
        "${virsh[@]}" destroy "$vm"
    fi
    "${virsh[@]}" undefine "$vm"
fi
if "$force"; then
    sudo -n rm -f -- "$disk" "$seed"
fi
sudo -n qemu-img create -f qcow2 -o preallocation=off "$disk" "${size}G"
sudo -n chown qemu:qemu "$disk"
sudo -n chmod 600 "$disk"
sudo -n install -o qemu -g qemu -m 0600 -- "$media" "$seed"
sudo -n restorecon -R "$storage"

# Keep both CDs mounted through Setup reboots. SeaBIOS falls back to CD on the blank disk.
virt-install --connect qemu:///system --name "$vm" --virt-type kvm --machine q35 \
    --vcpus 2 --memory 2560 --os-variant win2k22 --import --boot hd,cdrom,uefi=off \
    --disk "path=$disk,format=qcow2,device=disk,bus=sata" \
    --disk "path=$windows,device=cdrom,bus=sata" \
    --disk "path=$seed,device=cdrom,bus=sata" \
    --network "network=$net,model=e1000e" --graphics vnc,listen=127.0.0.1 --noautoconsole
