#!/bin/bash
# Keep the original data archive and prepare a local, unpublished IPK.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "$1")
out=$(realpath -m "$2")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
ar x "$src" debian-binary data.tar.gz control.tar.gz
if tar tzf data.tar.gz | grep -E '(^|/)etc/tuxbox/[^ ]*[^/]$'; then exit 1; fi
mkdir ctl
tar xzf control.tar.gz -C ctl
bash "$here/config.sh" ctl/postinst
bash -n ctl/postinst
arch=$(sed -n 's/^Architecture: //p' ctl/control)
name=$(sed -n 's/^Package: //p' ctl/control)
version=$(sed -n 's/^Version: //p' ctl/control)
case "$arch" in
    cortexa15hf-neon-vfpv4|mips32el)
        # Existing versions must compare newer for opkg to run the new hooks.
        version=$version.1
        sed -i "s/^Version: .*/Version: $version/" ctl/control ;;
    aarch64) ;;
    *) exit 1 ;;
esac
mkdir -p "$out/$arch"
fn="$out/$arch/${name}_${version#*:}_${arch}.ipk"
tar --sort=name --mtime=@0 --owner=0 --group=0 -C ctl -cf - ./control ./postinst ./preinst ./prerm | gzip -n > control.tar.gz
ar rcD new.ipk debian-binary control.tar.gz data.tar.gz
cmp data.tar.gz <(ar p new.ipk data.tar.gz)
cp new.ipk "$fn"
sha256sum "$fn"
