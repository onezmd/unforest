#!/usr/bin/env bash
# Exact rollback point: cold copy of dc02 and fichiers plus restaurer.sh [--verifier]. DC01 stays off.
# Usage: point-retour.sh NAME   (e.g. avant-E16, failles). The last line printed is the backup directory.
set -euo pipefail
export LC_ALL=C
source "$(dirname -- "${BASH_SOURCE[0]}")/noms.sh"
name=${1:?Usage: point-retour.sh NAME}
[[ $name =~ ^[A-Za-z0-9._-]{1,40}$ ]] || { echo "Invalid name: $name" >&2; exit 1; }
stamp=$(date -u +%Y%m%dT%H%M%SZ)
D=/srv/labo/sauvegardes/$name-$stamp
sudo mkdir -m 700 "$D"
[[ $(sudo env LC_ALL=C virsh -c qemu:///system domstate "$LAB_VM") == "shut off" ]] || { echo "DC01 must be off" >&2; exit 1; }
echo "Stopping fichiers then dc02 (cold copy)..."
sudo podman stop -t 20 fichiers dc02 >/dev/null
for c in dc02 fichiers; do
  sudo tar --xattrs '--xattrs-include=*' --acls --selinux -cf "$D/$c-data.tar" -C /srv/labo "$c"
done
sudo podman start dc02 >/dev/null; sleep 5; sudo podman start fichiers >/dev/null
sudo nft list ruleset | sudo tee "$D/nft-ruleset.txt" >/dev/null
sums=$(sudo bash -c "cd $D && sha256sum dc02-data.tar fichiers-data.tar")
sudo tee "$D/restaurer.sh" >/dev/null <<SCRIPT
#!/usr/bin/env bash
# unforest : point de retour exact « $name », créé le $stamp (UTC). DC01 reste éteint.
set -euo pipefail
export LC_ALL=C
cd -- "\$(dirname -- "\${BASH_SOURCE[0]}")"
sha256sum --check <<'SHA256'
$sums
SHA256
tar -tf dc02-data.tar >/dev/null; tar -tf fichiers-data.tar >/dev/null
[[ "\${1:-}" == --verifier ]] && exit 0
podman stop -t 20 fichiers dc02
for c in dc02 fichiers; do
  prev=\$(mktemp -d -- "/srv/labo/\$c-avant-restauration.XXXXXXXX")
  mv -T -- "/srv/labo/\$c" "\$prev"; echo "Ancien /srv/labo/\$c gardé dans \$prev"
  tar --xattrs '--xattrs-include=*' --acls --selinux -xf "\$c-data.tar" -C /srv/labo
done
podman start dc02; sleep 5; podman start fichiers
echo "Restauré. Vérifier : executer.py --etape E14 --refaire"
SCRIPT
sudo chmod 700 "$D/restaurer.sh"
sudo ls -la "$D" >&2
echo "$D"
