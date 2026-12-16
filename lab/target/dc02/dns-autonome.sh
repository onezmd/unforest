#!/usr/bin/env bash
# Make dc02 independent of DC01 for DNS before DC01 is shut down (found by the first real E13 run):
#  - dc02 resolves names through its own Samba DNS (container --dns 10.50.0.20 instead of DC01),
#  - external names go to the lab host resolver (dns forwarder 10.50.0.1 instead of DC01).
# The container is recreated identically (same image id, IP, hostname, mounts); its data stays on disk.
# A rollback script is written next to the backup.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/../../noms.sh"
name=dc02 ip=10.50.0.20 dc01=10.50.0.10 forwarder=10.50.0.1 data=/srv/labo/dc02
pod=(sudo -n podman)
fail() { printf 'ÉCHEC %s\n' "$*" >&2; exit 1; }
ok() { printf 'OK  %s\n' "$*"; }

: "${LAB_ADMIN_PASSWORD:?Charger $LAB_CONFIG/labo.env}"
[[ $("${pod[@]}" inspect -f '{{.State.Running}}' "$name") == true ]] || fail "$name n'est pas en service."
image=$("${pod[@]}" inspect -f '{{.Image}}' "$name")
mac=$("${pod[@]}" inspect -f '{{(index .NetworkSettings.Networks "'"$LAB_NET"'").MacAddress}}' "$name")
[[ $(sudo -n grep -c '^[[:space:]]*dns forwarder[[:space:]]*=' "$data/etc/smb.conf") == 1 ]] ||
    fail "Une seule ligne « dns forwarder » est attendue dans smb.conf."

stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup=/srv/labo/sauvegardes/dns-autonome-$stamp
sudo -n mkdir -m 700 -- "$backup"
sudo -n cp -a -- "$data/etc/smb.conf" "$backup/smb.conf.avant"
"${pod[@]}" inspect "$name" | sudo -n tee "$backup/dc02-inspect.json" >/dev/null
sudo -n tee "$backup/restaurer.sh" >/dev/null <<EOF
#!/usr/bin/env bash
# Undo dns-autonome $stamp: previous smb.conf and a dc02 container resolving through DC01 again.
set -euo pipefail
cd -- "\$(dirname -- "\${BASH_SOURCE[0]}")"
podman stop -t 30 $name
cp -a -- smb.conf.avant $data/etc/smb.conf
podman rm $name
podman run -d --name $name --hostname $name --privileged --init --restart unless-stopped \\
    --network $LAB_NET --ip $ip --mac-address $mac --dns $dc01 --dns-search pme.lan \\
    -v $data/lib:/var/lib/samba:Z -v $data/etc:/etc/samba:Z $image
echo 'dc02 restauré : lancer lab/demarrer-labo.sh pour vérifier.'
EOF
sudo -n chmod 700 "$backup/restaurer.sh"
sudo -n bash -n "$backup/restaurer.sh"
ok "Sauvegarde et retour arrière : $backup"

sudo -n sed -i "s/^\([[:space:]]*dns forwarder[[:space:]]*=\).*/\1 $forwarder/" "$data/etc/smb.conf"
"${pod[@]}" exec "$name" testparm -s >/dev/null 2>&1 || {
    sudo -n cp -a -- "$backup/smb.conf.avant" "$data/etc/smb.conf"; fail "testparm refuse smb.conf, ancien fichier remis."; }
ok "Redirecteur DNS : $("${pod[@]}" exec "$name" testparm -s --parameter-name='dns forwarder' 2>/dev/null)"

"${pod[@]}" stop -t 30 "$name" >/dev/null
"${pod[@]}" rm "$name" >/dev/null
"${pod[@]}" run -d --name "$name" --hostname "$name" --privileged --init --restart unless-stopped \
    --network "$LAB_NET" --ip "$ip" --mac-address "$mac" --dns "$ip" --dns-search pme.lan \
    -v "$data/lib:/var/lib/samba:Z" -v "$data/etc:/etc/samba:Z" "$image" >/dev/null
ok "Conteneur recréé (même image $image, même IP et MAC $mac, DNS $ip)."

for _ in $(seq 60); do "${pod[@]}" exec "$name" samba-tool drs showrepl >/dev/null 2>&1 && break; sleep 2; done
"${pod[@]}" exec "$name" samba-tool drs showrepl >/dev/null 2>&1 || fail "Samba ne répond pas après 120 s."
ok "Samba répond."

ns=$("${pod[@]}" exec "$name" awk '/^nameserver/{print $2}' /etc/resolv.conf | paste -sd,)
[[ $ns == "$ip" ]] || fail "resolv.conf de dc02 : $ns (attendu $ip)."
ok "dc02 se sert de son propre DNS : $ns"
own=$("${pod[@]}" exec "$name" dig +short +time=2 +tries=2 dc02.pme.lan A)
[[ $own == "$ip" ]] || fail "dc02.pme.lan résolu en « $own » par dc02."
ok "dc02 résout son propre nom : $own"
ext=$("${pod[@]}" exec "$name" dig +short +time=3 +tries=2 debian.org A | head -1)
[[ -n $ext ]] || fail "Pas de réponse pour un nom extérieur via le redirecteur $forwarder."
ok "Noms extérieurs résolus via $forwarder : debian.org → $ext"

for nc in DC=pme,DC=lan CN=Configuration,DC=pme,DC=lan CN=Schema,CN=Configuration,DC=pme,DC=lan \
          DC=DomainDnsZones,DC=pme,DC=lan DC=ForestDnsZones,DC=pme,DC=lan; do
    PASSWD=$LAB_ADMIN_PASSWORD sudo -n --preserve-env=PASSWD podman exec -e PASSWD "$name" \
        samba-tool drs replicate "$name" dc01.pme.lan "$nc" -U 'PME\administrator' >/dev/null 2>&1 ||
        fail "Réplication forcée de $nc depuis DC01."
done
ok "Réplication depuis DC01 forcée sur les 5 partitions."
