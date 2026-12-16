#!/usr/bin/env bash
# Join a Samba AD DC container (DC02, 10.50.0.20) to the Windows domain pme.lan as a second DC.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/../../noms.sh"
name=dc02 ip=10.50.0.20 dc01=10.50.0.10 data=/srv/labo/dc02 image=$UNFOREST_PREFIX/samba-dc
force=false
case ${1:-} in '') ;; --force) force=true ;; *) fail 'Usage: create-dc02.sh [--force]' ;; esac
: "${LAB_ADMIN_PASSWORD:?Set LAB_ADMIN_PASSWORD (PME\\administrator)}"
sudo -n true 2>/dev/null || fail 'Refresh your sudo credentials with sudo -v first.'
mountpoint -q /srv/labo || fail 'Mount the lab volume at /srv/labo first.'
pod=(sudo -n podman)

"${pod[@]}" network exists "$LAB_NET" ||
    "${pod[@]}" network create -d bridge --interface-name "$LAB_BRIDGE" -o mode=unmanaged \
        --subnet 10.50.0.0/24 --gateway 10.50.0.1 --disable-dns "$LAB_NET" >/dev/null
"${pod[@]}" build -q -t "$image" -f "$here/Containerfile" "$here" >/dev/null

if "${pod[@]}" container exists "$name"; then
    "$force" || fail "$name exists. Use --force to demote it, remove it and join again."
    # Demote first so DC01 does not keep a ghost DC; the next join also cleans leftovers.
    sudo -n env PASSWD="$LAB_ADMIN_PASSWORD" podman exec -e PASSWD "$name" \
        samba-tool domain demote -U 'PME\administrator' >/dev/null 2>&1 ||
        printf 'Demotion failed or not needed; the join will clean up old objects.\n'
    "${pod[@]}" rm -f "$name" >/dev/null
    sudo -n rm -rf -- "$data"
fi
sudo -n mkdir -p "$data/lib" "$data/etc"
run=(run -d --name "$name" --hostname "$name" --privileged --init --restart unless-stopped
     --network "$LAB_NET" --ip "$ip" --dns "$dc01" --dns-search pme.lan
     -v "$data/lib:/var/lib/samba:Z" -v "$data/etc:/etc/samba:Z" "$image")
"${pod[@]}" "${run[@]}" >/dev/null

if ! sudo -n test -f "$data/lib/private/sam.ldb"; then
    for _ in $(seq 1 30); do
        "${pod[@]}" exec "$name" dig +short +time=1 +tries=1 SRV _ldap._tcp.pme.lan | grep -q dc01 && break
        sleep 2
    done
    printf 'Joining pme.lan as %s.\n' "$name"
    sudo -n env PASSWD="$LAB_ADMIN_PASSWORD" podman exec -e PASSWD "$name" \
        samba-tool domain join pme.lan DC -U 'PME\administrator' --dns-backend=SAMBA_INTERNAL \
        --option='ad dc functional level = 2016' --option="dns forwarder = $dc01" 2>&1 |
        grep -Eo 'Joined domain.*|Join failed.*' || true
    sudo -n test -f "$data/lib/private/sam.ldb" || fail 'Join failed.'
    "${pod[@]}" restart "$name" >/dev/null
fi
printf 'Waiting for Samba on %s.\n' "$ip"
for _ in $(seq 1 60); do
    "${pod[@]}" exec "$name" samba-tool drs showrepl >/dev/null 2>&1 && break
    sleep 2
done
# Windows refuses dynamic NS updates; the A, CNAME and SRV records are what replication needs.
"${pod[@]}" exec "$name" samba_dnsupdate >/dev/null 2>&1 || true
printf '%s is a domain controller for pme.lan. Run verify-dc02.sh next.\n' "$name"
