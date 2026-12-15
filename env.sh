# Project-specific temporary files stay outside the shared toolchain.
source "${CTR_SDK_ROOT:-/mnt/c/devkitPro/3ds}/env.sh" || return 1
export TMPDIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/intermediate"
mkdir -p "$TMPDIR"
