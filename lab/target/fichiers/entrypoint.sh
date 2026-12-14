#!/bin/sh
# Before the domain join, idle; afterwards run winbindd and smbd in the foreground.
set -eu
if [ -f /var/lib/samba/private/secrets.tdb ] && net ads testjoin >/dev/null 2>&1; then
    winbindd --foreground --no-process-group &
    exec smbd --foreground --no-process-group --debug-stdout
fi
exec sleep infinity
