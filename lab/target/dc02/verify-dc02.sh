#!/usr/bin/env bash
# Check two-way AD replication between DC01 (Windows) and DC02 (Samba).
set -uo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
lab=$(cd -- "$here/../.." && pwd)
failed=0
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; failed=1; }
pod=(sudo -n podman)
x() { "${pod[@]}" exec dc02 "$@"; }

[[ $("${pod[@]}" inspect -f '{{.State.Running}}' dc02 2>/dev/null) == true ]] && pass 'dc02 container is running' || fail 'dc02 container is running'
[[ $(dig @10.50.0.10 +short dc02.pme.lan) == 10.50.0.20 ]] && pass 'DC01 DNS resolves dc02.pme.lan' || fail 'DC01 DNS resolves dc02.pme.lan'
repl=$(x samba-tool drs showrepl 2>&1)
ok=$(grep -c 'was successful' <<< "$repl"); bad=$(grep -Ec '[1-9][0-9]* consecutive failure' <<< "$repl")
(( ok >= 5 && bad == 0 )) && pass "DC02 inbound replication ($ok partitions, no failure)" || fail "DC02 inbound replication ($ok ok, $bad failing)"
x samba-tool user show julien.morel >/dev/null 2>&1 && pass 'DC02 has julien.morel from DC01' || fail 'DC02 has julien.morel from DC01'

probe="probe$(date +%s)"
if x samba-tool user create "$probe" "Pr0be-$RANDOM-$RANDOM!" >/dev/null 2>&1; then
    script=$(mktemp --suffix=.ps1)
    sed "s/__PROBE__/$probe/" "$here/dc01-pull.ps1" > "$script"
    out=$(LAB_WINRM_USER='PME\administrator' "$lab/source/run-remote.sh" "$script" 2>&1 || true)
    rm -f -- "$script"
    grep -q 'PROBE=True' <<< "$out" && pass 'DC01 receives an account created on DC02' || fail "DC01 receives an account created on DC02: $out"
    grep -q 'DC01_FAILURES_FROM_DC02=0' <<< "$out" && pass 'DC01 inbound replication from DC02' || fail 'DC01 inbound replication from DC02'
    x samba-tool user delete "$probe" >/dev/null 2>&1
else
    fail 'Create a probe account on DC02'
fi
exit "$failed"
