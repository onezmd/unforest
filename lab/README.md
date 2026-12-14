# PME Dupont source lab

The Fedora 45 host runs `n9la-dc01` on `qemu:///system` with 2 vCPUs, 2560 MiB of RAM, a SATA qcow2 disk and an `e1000e` NIC. The isolated `n9la-src` network has no DHCP, DNS forwarding or Internet route. Fedora is `10.50.0.1`, and DC01 is `10.50.0.10/24` with gateway `10.50.0.1` and local DNS at `127.0.0.1`.

## Prepare the host

```bash
cd ~/n9la/lab
sudo dnf install xorriso python3 policycoreutils-python-utils openssh-clients sshpass bind-utils openldap-clients samba-client wimlib-utils
virsh -c qemu:///system uri
findmnt /srv/labo
df -h /srv/labo
```

- Use `/srv/donnees/iso/SERVER_EVAL_x64FRE_en-us.iso` or set `LAB_WINDOWS_ISO` to its absolute path. QEMU must be able to traverse the ISO's parent directories and read the file under Fedora's DAC and SELinux policies. `/srv/labo` must be mounted. The VM script labels that volume `virt_image_t` with a persistent SELinux rule.
- Obtain the matching x64 **Windows Server 2022 Languages and Optional Features ISO** from Microsoft. Put its neutral amd64 OpenSSH Client and OpenSSH Server CABs in `/srv/donnees/iso/fod-2022`, or set `LAB_OPENSSH_FOD_DIR` to the directory holding both CABs. Server 2022 requires an offline feature source on this network. [Microsoft Features on Demand documentation](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/features-on-demand-v2--capabilities) · [Microsoft OpenSSH offline install guide](https://learn.microsoft.com/en-us/troubleshoot/windows-server/system-management-components/cant-install-openssh-features)
- The default **12 GiB virtual disk** is an experiment on this host. Microsoft gives a 32 GB minimum. If Setup rejects the disk, or servicing and AD DS run out of space, provision backing storage with sufficient headroom and use `LAB_DISK_GIB=32 ./source/create-vm.sh --force`. A sparse disk can advertise 32 GiB on a 14 GiB volume and still exhaust the volume as it grows. Watch `df -h /srv/labo`. [Microsoft hardware requirements](https://learn.microsoft.com/en-us/windows-server/get-started/hardware-requirements)

### Confirm the WIM image name

Mount the installation ISO read-only to avoid copying the WIM onto the small lab volume.

```bash
iso=${LAB_WINDOWS_ISO:-/srv/donnees/iso/SERVER_EVAL_x64FRE_en-us.iso}
wim_mount=$(mktemp -d)
sudo mount -o loop,ro "$iso" "$wim_mount"
wiminfo "$wim_mount/sources/install.wim"
sudo umount "$wim_mount"
rmdir "$wim_mount"
```

Alternatively, `7z l "$iso"` shows the exact image-file path. On a filesystem with several GiB free, extract it with `7z x -o/path/to/scratch "$iso" sources/install.wim`, then run `wiminfo /path/to/scratch/sources/install.wim` or `7z l /path/to/scratch/sources/install.wim`. Use `install.esd` if the ISO has an ESD. In `wiminfo`, select the entry whose display name is **Windows Server 2022 Datacenter Evaluation** and whose installation type is **Server Core**. The template selects `/IMAGE/NAME` using the expected `Windows Server 2022 SERVERDATACENTERCORE`. If the local media uses a different `Name`, export the exact value as `LAB_WINDOWS_IMAGE_NAME` before building. [Example WIM metadata](https://forum.opsi.org/viewtopic.php?t=12949)

## Build and verify

Run this on Fedora after putting the two CABs in place. Enter three different strong lab-only passwords. Use 12–127 printable ASCII characters without spaces, including upper/lower case, a digit and punctuation. The user password seeds the 15 fictitious accounts. Keep it available for later verification. With `sshpass` installed, provisioning after the initial inputs and `sudo -v` runs headlessly.

```bash
cd ~/n9la/lab
(
    set -e
    export LAB_OPENSSH_FOD_DIR=/srv/donnees/iso/fod-2022
    read -rsp 'DC01 Administrator password: ' LAB_ADMIN_PASSWORD; printf '\n'
    read -rsp 'DSRM password: ' LAB_DSRM_PASSWORD; printf '\n'
    read -rsp 'Lab user password: ' LAB_USER_PASSWORD; printf '\n'
    export LAB_ADMIN_PASSWORD LAB_DSRM_PASSWORD LAB_USER_PASSWORD
    sudo -v
    ./source/build-media.sh
    ./source/create-vm.sh
    ./source/run-remote.sh ./source/promote-dc.ps1
    LAB_SSH_USER='pme\administrator' ./source/run-remote.sh ./source/populate.ps1
    ./source/verify.sh
)
```

| Step | Estimated time on the i5 host | How to tell it worked |
| --- | --- | --- |
| `build-media.sh` | Under 1 minute | `n9la-seed.iso` exists with mode `0600`. The ISO contains the rendered answer file, three PowerShell scripts and both CABs. |
| `create-vm.sh` | Under 1 minute to launch, then 15–45 minutes for Windows and the offline feature | `virsh -c qemu:///system domstate n9la-dc01` reports `running`, then TCP 22 becomes reachable. |
| `run-remote.sh promote-dc.ps1` | 5–15 minutes after SSH is ready, including reboot | `dig @10.50.0.10 +short SRV _ldap._tcp.pme.lan` returns `dc01.pme.lan.` on port 389. |
| `run-remote.sh populate.ps1` | 1–5 minutes after the DC is ready | The script reports `C:\n9la\source-summary.json`. |
| `verify.sh` | Under 1 minute | All checks print `PASS` and the exit code is zero. |

Windows Setup wipes guest disk 0 and uses a BIOS/MBR layout with an active NTFS system partition and a Windows partition. This keeps the layout simple and works with SeaBIOS without an EFI partition or variable store. A blank disk falls through to the installer CD. After Setup writes the MBR, the installed disk boots first. Both CDs stay attached for first logon. If Setup stalls, get the localhost-only VNC display with `virsh -c qemu:///system vncdisplay n9la-dc01` and check `C:\Windows\Panther\setuperr.log` or `C:\n9la\bootstrap.log` once available.

First logon uses the built-in Administrator once to configure networking, WinRM and OpenSSH. WinRM Basic over HTTP sends credentials in clear text, so the bootstrap permits TCP 5985 only from Fedora's `10.50.0.1`. SSH is the provisioning transport and is also restricted to that host address. `run-remote.sh` copies each script via SFTP, then runs it with Windows PowerShell. DSRM and user passwords travel through the encrypted SSH session on standard input. Without `sshpass`, OpenSSH can prompt on the terminal for each copy and execution, or authenticate using a configured key. The helper records the host key on first use in `lab/known_hosts` and rejects a changed key. After an intentional rebuild, run `ssh-keygen -f ./known_hosts -R 10.50.0.10` if a key was recorded.

Promotion uses `Win2012R2` for both domain and forest levels to allow a later Samba AD DC join with a Samba release that supports those levels. After the reboot, the population helper waits for AD DNS and the guest script waits for SYSVOL and NETLOGON. `LAB_WAIT_SECONDS` sets the host wait timeout, which defaults to 3600 seconds. Pass `LAB_SSH_USER='pme\administrator'` when running other scripts after promotion. [Microsoft functional-level parameters](https://learn.microsoft.com/en-us/powershell/module/addsdeployment/install-addsforest?view=windowsserver2022-ps)

### Verify policies and keep the baseline

Host checks cover the running VM, ICMP, AD DNS, an LDAP bind as `julien.morel`, SMB share enumeration and the expected access to `Commun` and `Commercial` with denial on `Compta`. The LDAP simple bind is confined to this isolated lab. `verify.sh` exits nonzero on any failure.

On DC01, use `Get-Content C:\n9la\source-summary.json -Raw` to read the inventory baseline. `Get-ADDefaultDomainPasswordPolicy` should show minimum length 12 and lockout threshold 5. The password policy GPO is linked at the domain root with highest precedence because domain account policies apply there. The drive map links to the four department OUs and uses membership targeting to map `P:` to the correct share. The banner links to `Ordinateurs` and `Domain Controllers`. The accounting removable-storage restriction is a user policy linked to `Comptabilite`. To exercise client-side processing later, join a Windows test client, move its computer account to `Ordinateurs`, sign in as a department user and check `gpresult /r` and `net use P:`. Use an accounting account to check removable-storage denial. [Microsoft account policy scope](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-10/security/threat-protection/security-policy-settings/account-policies)

Populate can run again after an interrupted deployment. It keeps existing enabled users' passwords and seed files and reapplies lab permissions. `create-vm.sh --force` destroys and recreates the source guest and its disk. It preserves the isolated network definition.

The seed ISO contains the Administrator password in plaintext. Keep both copies private. Once verification passes, eject the seed and remove the two generated copies.

```bash
seed_cd=$(virsh -c qemu:///system domblklist n9la-dc01 --details |
    awk '$2 == "cdrom" && $4 == "/srv/labo/n9la-seed.iso" { print $3 }')
if [[ -n $seed_cd ]]; then
    virsh -c qemu:///system change-media n9la-dc01 "$seed_cd" --eject --live --config &&
        sudo rm -- /srv/labo/n9la-seed.iso && rm -- ./n9la-seed.iso
fi
```

On Server Core, check the installed edition with `dism.exe /Online /Get-CurrentEdition`, the installation type with `(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').InstallationType`, and license status with `cscript.exe //NoLogo C:\Windows\System32\slmgr.vbs /xpr`. Microsoft requires Internet activation within the first 10 days to avoid automatic shutdown. The isolated setup is intended for feasibility testing during that initial window. [Microsoft Evaluation Center](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-server-2022)
