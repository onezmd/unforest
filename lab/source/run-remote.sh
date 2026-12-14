#!/usr/bin/env bash
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
(( $# == 1 )) && [[ -f $1 && -r $1 && $1 == *.ps1 ]] || fail 'Usage: run-remote.sh <file.ps1>'
file=$(realpath -- "$1")
lab=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
ip=10.50.0.10
ssh_user=${LAB_SSH_USER:-administrator}
wait_seconds=${LAB_WAIT_SECONDS:-3600}
[[ $wait_seconds =~ ^(0|[1-9][0-9]{0,4})$ ]] || fail 'LAB_WAIT_SECONDS must be an integer from 0 to 99999.'

parameter=''
secret=''
case ${file##*/} in
    promote-dc.ps1)
        parameter=DsrmPassword
        secret=${LAB_DSRM_PASSWORD:?Set LAB_DSRM_PASSWORD}
        ;;
    populate.ps1)
        parameter=UserPassword
        secret=${LAB_USER_PASSWORD:?Set LAB_USER_PASSWORD}
        command -v dig >/dev/null || fail 'Install dig to wait for AD DNS.'
        ;;
esac
if [[ -n $parameter && ${#secret} -lt 12 ]]; then
    fail 'Use a complex lab password of at least 12 characters.'
fi

for cmd in ssh scp iconv timeout; do
    command -v "$cmd" >/dev/null || fail "Missing command: $cmd"
done
ssh_opts=(-F /dev/null -o "User=$ssh_user" -o ConnectTimeout=8 -o NumberOfPasswordPrompts=1
          -o StrictHostKeyChecking=accept-new -o "UserKnownHostsFile=$lab/known_hosts" -o GlobalKnownHostsFile=/dev/null)
auth=()
if [[ -n ${LAB_ADMIN_PASSWORD:-} ]] && command -v sshpass >/dev/null; then
    export SSHPASS=$LAB_ADMIN_PASSWORD
    auth=(sshpass -e)
    ssh_opts+=(-o PreferredAuthentications=password)
fi
unset LAB_ADMIN_PASSWORD LAB_DSRM_PASSWORD LAB_USER_PASSWORD
umask 077
printf 'Waiting for SSH%s on %s (up to %s seconds).\n' "${parameter:+ for ${file##*/}}" "$ip" "$wait_seconds"
deadline=$((SECONDS + wait_seconds))
while :; do
    # The inner Bash expands the address when opening the TCP socket.
    # shellcheck disable=SC2016
    if timeout 2 bash -c ': >/dev/tcp/$1/22' _ "$ip" 2>/dev/null; then
        if [[ $parameter != UserPassword ]] ||
            dig "@$ip" +short +time=1 +tries=1 SRV _ldap._tcp.pme.lan | grep -Eiq '^[0-9]+ [0-9]+ 389 dc01\.pme\.lan\.$'; then
            break
        fi
    fi
    (( SECONDS < deadline )) || fail "DC01 did not become ready at $ip."
    sleep 5
done

read -r id < /proc/sys/kernel/random/uuid
remote_file="n9la-$id.ps1"
"${auth[@]}" scp "${ssh_opts[@]}" -- "$file" "$ip:$remote_file"

# The remote command carries only the temporary filename and parameter name. Send the secret on stdin.
command=$(cat <<'PS'
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$path = Join-Path (Get-Location).Path 'FILE_TOKEN'
$parameter = 'PARAMETER_TOKEN'
try {
    $arguments = @{}
    if ($parameter) {
        $bytes = [Convert]::FromBase64String([Console]::ReadLine())
        $arguments[$parameter] = ConvertTo-SecureString ([Text.Encoding]::UTF8.GetString($bytes)) -AsPlainText -Force
    }
    & $path @arguments
} finally {
    Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue
}
PS
)
command=${command/FILE_TOKEN/$remote_file}
command=${command/PARAMETER_TOKEN/$parameter}
encoded=$(printf '%s' "$command" | iconv -f UTF-8 -t UTF-16LE | base64 -w0)
{
    printf '%s' "$secret" | base64 -w0
    printf '\n'
} | "${auth[@]}" ssh -T "${ssh_opts[@]}" "$ip" \
    "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $encoded"
