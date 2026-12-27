#!/bin/bash
# PUB2112A 24.12.2026 (WSL): fa_corectura.py with the build's own Python 3.14 (patched by OE-Alliance, the magic number of the receivers), through any uninative loader still on
# the disk; the arguments are the ones of fa_corectura.py. The repository of the image: HDS_IMAGINE; the folder of the build: HDS_OE
set -euo pipefail
A=$(cd "$(dirname "$0")" && pwd); B=${HDS_OE:-$HOME/oe/build-enviroment-60/builds/hds070}; I=${HDS_IMAGINE:?the git repository of the image}
primul() { local x; for x in "$@"; do [ -e "$x" ] && { echo "$x"; return; }; done; echo "OPRIT: nu gasesc $1" >&2; return 1; }
PY=$(primul "$B"/*/tmp/work/*/*/*/recipe-sysroot-native/usr/bin/python3-native/python3); LD=$(primul "$B"/*/tmp/sysroots-uninative/x86_64-linux/lib/ld-linux-x86-64.so.2)
SR=${PY%/usr/bin/python3-native/python3}; T=$(mktemp -d /var/tmp/hds-corectura.XXXX); trap 'rm -rf "$T"' EXIT
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'
cp "$A/../../../files/hds-nand-mica.py" "$T/"
[ $# = 6 ] || [ $# -ge 8 ] || { sed -n '5,12p' "$A/fa_corectura.py"; exit 2; }
PYTHONNODEBUGRANGES=1 PYTHONDONTWRITEBYTECODE=1 "$LD" --library-path "$(dirname "$LD"):$SR/usr/lib:$SR/lib" "$PY" "$A/fa_corectura.py" "$1" "$I" "$2" "$3" "$4" "$5" "$T/hds-nand-mica.py" "$6" "${7:-}" "${8:-}" "${@:9}"
