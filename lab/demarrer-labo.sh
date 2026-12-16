#!/usr/bin/env bash
# Start the unforest lab after a server reboot: DC01 (unless it has been stopped on purpose by E13 or later),
# then dc02, fichiers and poste-test, then wait for replication and run both verification scripts.
set -uo pipefail
lab=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
virsh=(sudo -n env LC_ALL=C virsh -c qemu:///system)  # domstate must read "running", not the French label
pod=(sudo -n podman)
etat="$lab/agents/executeur/out/etat.json"
source "$lab/noms.sh"

dc01_retired() {
    # From E13 on, DC01 is meant to be off: do not bring it back behind the operator's back.
    [[ -f $etat ]] && python3 -I - "$etat" <<'PY'
import json, sys
state = json.load(open(sys.argv[1], encoding="utf-8"))
steps = state.get("etapes", state)
done = {k for k, v in steps.items() if isinstance(v, dict) and v.get("etat") == "fait" or v == "fait"}
sys.exit(0 if {"E13", "E16"} & done else 1)
PY
}

"${virsh[@]}" net-start "$LAB_NET" 2>/dev/null || true
if dc01_retired; then
    echo "DC01 : laissé éteint (E13 ou E16 fait)."
    with_dc01=0
else
    [[ $("${virsh[@]}" domstate "$LAB_VM") == running ]] || "${virsh[@]}" start "$LAB_VM"
    with_dc01=1
fi
for c in dc02 fichiers poste-test; do
    "${pod[@]}" container exists "$c" && "${pod[@]}" start "$c" >/dev/null && echo "$c : démarré"
done

if (( with_dc01 )); then
    printf 'Attente de WinRM sur DC01'
    for _ in $(seq 60); do timeout 3 bash -c 'echo > /dev/tcp/10.50.0.10/5985' 2>/dev/null && break; printf .; sleep 5; done
    echo
    # Partitions that failed while DC01 was booting only retry on the next schedule: pull them now.
    source "$LAB_CONFIG/labo.env"
    for p in DC=pme,DC=lan CN=Configuration,DC=pme,DC=lan DC=DomainDnsZones,DC=pme,DC=lan DC=ForestDnsZones,DC=pme,DC=lan; do
        PASSWD=$LAB_ADMIN_PASSWORD sudo -n --preserve-env=PASSWD podman exec -e PASSWD dc02 \
            samba-tool drs replicate dc02 dc01.pme.lan "$p" -U administrator >/dev/null 2>&1 || echo "réplication forcée de $p : échec"
    done
    set -a; source "$LAB_CONFIG/labo.env"; set +a
    "$lab/source/verify.sh" | grep -E 'PASS|FAIL'
    "$lab/target/dc02/verify-dc02.sh" | grep -E 'PASS|FAIL'
fi
