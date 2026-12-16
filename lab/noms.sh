# Names of the lab's host resources; source this file. See agents/common/noms.py for the rules.
_unforest_lab=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
UNFOREST_PREFIX=${UNFOREST_PREFIX:-$(cat "$_unforest_lab/.prefix" 2>/dev/null || true)}
UNFOREST_PREFIX=${UNFOREST_PREFIX:-unforest}
[[ $UNFOREST_PREFIX =~ ^[a-z][a-z0-9]{1,15}$ ]] || { echo "Invalid lab prefix: $UNFOREST_PREFIX" >&2; return 1 2>/dev/null || exit 1; }
LAB_VM=$UNFOREST_PREFIX-dc01
LAB_NET=$UNFOREST_PREFIX-src
LAB_BRIDGE=virbr-$UNFOREST_PREFIX-src
LAB_CONFIG=$HOME/.config/$UNFOREST_PREFIX
unset _unforest_lab
