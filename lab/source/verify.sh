#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
source "$(dirname -- "${BASH_SOURCE[0]}")/../noms.sh"

ip=10.50.0.10
account=julien.morel
failed=0
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*" >&2; failed=1; }

if [[ $(virsh -c qemu:///system domstate "$LAB_VM") == running ]]; then
    pass "$LAB_VM is running"
else
    fail "$LAB_VM is running"
fi
if ping -c 2 -W 2 "$ip" >/dev/null; then pass "Ping $ip"; else fail "Ping $ip"; fi

if command -v dig >/dev/null; then
    if dig "@$ip" +short +time=2 +tries=1 SRV _ldap._tcp.pme.lan |
        grep -Eiq '^[0-9]+ [0-9]+ 389 dc01\.pme\.lan\.$'; then
        pass 'DNS SRV _ldap._tcp.pme.lan points to dc01.pme.lan:389'
    else
        fail 'DNS SRV _ldap._tcp.pme.lan'
    fi
elif command -v host >/dev/null; then
    if host -W 2 -t SRV _ldap._tcp.pme.lan "$ip" | grep -Eiq ' 389 dc01\.pme\.lan\.$'; then
        pass 'DNS SRV _ldap._tcp.pme.lan points to dc01.pme.lan:389'
    else
        fail 'DNS SRV _ldap._tcp.pme.lan'
    fi
else
    fail 'DNS check requires dig or host'
fi

if [[ -z ${LAB_USER_PASSWORD:-} ]]; then
    fail 'Set LAB_USER_PASSWORD for the LDAP and SMB checks'
    exit "$failed"
fi
if command -v ldapsearch >/dev/null; then
    # ldapsearch takes the password from a private file to keep it out of process arguments.
    umask 077
    password_file=$(mktemp)
    trap 'rm -f -- "$password_file"' EXIT
    printf '%s' "$LAB_USER_PASSWORD" > "$password_file"
    if ldapsearch -LLL -x -H "ldap://$ip" -D "$account@pme.lan" -y "$password_file" \
        -o nettimeout=5 -l 8 -b 'DC=pme,DC=lan' "(sAMAccountName=$account)" sAMAccountName |
        grep -ix "sAMAccountName: $account" >/dev/null; then
        pass "LDAP bind and lookup as $account"
    else
        fail "LDAP bind and lookup as $account"
    fi
    rm -f -- "$password_file"
else
    fail 'LDAP check requires ldapsearch'
fi

if command -v smbclient >/dev/null; then
    smb=(smbclient -m SMB3 --use-kerberos=off -U "PME/$account" -t 8)
    if listing=$(PASSWD=$LAB_USER_PASSWORD "${smb[@]}" -g -L "$ip"); then
        printf '%s\n' "$listing" | awk -F '|' '$1 == "Disk" { print "  " $2 }'
        for share in Commun Compta Commercial Technique Direction; do
            if grep -F "Disk|$share|" <<< "$listing" >/dev/null; then pass "SMB lists $share"; else fail "SMB lists $share"; fi
        done
        for share in Commun Commercial; do
            if PASSWD=$LAB_USER_PASSWORD "${smb[@]}" "//$ip/$share" -c ls >/dev/null; then
                pass "SMB lets $account list $share"
            else
                fail "SMB lets $account list $share"
            fi
        done
        if denied=$(PASSWD=$LAB_USER_PASSWORD "${smb[@]}" "//$ip/Compta" -c ls 2>&1); then
            fail "SMB denies $account access to Compta"
        # Windows may refuse at the share (tree connect) or at the NTFS folder (listing): both deny access.
        elif [[ $denied == *'tree connect failed: NT_STATUS_ACCESS_DENIED'* ||
                $denied == *'NT_STATUS_ACCESS_DENIED listing'* ]]; then
            pass "SMB denies $account access to Compta"
        else
            fail "Unexpected SMB response for Compta: $denied"
        fi
    else
        fail "SMB share listing as $account"
    fi
else
    fail 'SMB checks require smbclient'
fi
exit "$failed"
