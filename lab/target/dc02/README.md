# DC02: Samba AD joins the Windows domain

`DC02` is a Samba 4.22 AD DC (Debian trixie container, 10.50.0.20) joined to `pme.lan` as a second domain controller
next to the Windows `DC01`. This is the first move of the migration: Samba replicates every account, group and GPO
container from Windows, both ways, before Windows is retired.

```bash
cd unforest/lab
source ~/.config/unforest/labo.env            # LAB_ADMIN_PASSWORD = PME\administrator
sudo -v
./target/dc02/create-dc02.sh              # --force: demote, remove and join again
./target/dc02/verify-dc02.sh              # 6 PASS expected
```

- Network: rootful podman network `unforest-src` in `unmanaged` mode on the libvirt bridge `virbr-unforest-src`. No DHCP, no Internet.
- Data: `/srv/labo/dc02/{lib,etc}` (about 45 MB). RAM: about 210 MB.
- The join uses `ad dc functional level = 2016` (domain and forest are at 2012 R2).
- `samba_dnsupdate` reports two failed NS updates: Windows refuses dynamic NS records. A, CNAME and SRV records are in place.
- **SYSVOL is not replicated** (Samba has no DFS-R). DC02 has the GPO objects but not their files in `Policies/`.
  Copying and translating them is the migrator agent's job.
- DC01 is snapshotted as `source-propre` (`virsh -c qemu:///system snapshot-revert unforest-dc01 source-propre`).
  Reverting DC01 after DC02 joined breaks replication (USN rollback): recreate DC02 with `--force` afterwards.

## DNS independence before DC01 is stopped

`create-dc02.sh` joins with DC01 as resolver and DNS forwarder, which the join needs. Before DC01 is shut down, run
`dns-autonome.sh` (lab environment loaded): it saves `smb.conf` and a rollback script under
`/srv/labo/sauvegardes/dns-autonome-<stamp>/`, sets `dns forwarder = 10.50.0.1` (lab host resolver), recreates the
container identically (same image id, IP, MAC, mounts) with `--dns 10.50.0.20`, then checks that dc02 resolves its own
name and external names and forces replication from DC01. E13 refuses to stop DC01 while dc02 still uses DC01 for DNS.
