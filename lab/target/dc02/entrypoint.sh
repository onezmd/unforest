#!/bin/sh
# Before the join, idle so that samba-tool can run; afterwards, run the DC in the foreground.
set -eu
if [ -f /var/lib/samba/private/sam.ldb ] && [ -f /etc/samba/smb.conf ]; then
    cp /var/lib/samba/private/krb5.conf /etc/krb5.conf
    exec samba --foreground --no-process-group --debug-stdout
fi
exec sleep infinity
