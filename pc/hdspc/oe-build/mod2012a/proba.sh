#!/bin/bash
# Offline opkg uses its host loader. Explicitly run the deferred target hooks with D set.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=$HOME/oe/build-enviroment-60/builds/hds070
bin=$(ls "$base"/*/tmp/sysroots-components/x86_64/opkg-native/usr/bin/opkg | head -1)
lib=$(cd "$(dirname "$bin")/../../.." && printf '%s:' "$PWD"/*/usr/lib)
arch=$(basename "$(dirname "$1")")
opkg() {
    LD_LIBRARY_PATH="$lib" /lib64/ld-linux-x86-64.so.2 "$bin" -f "$tmp/opkg.conf" -o "$tmp/root" \
       --add-arch "$arch:100" --nodeps "$@"
}
for p in "$@"; do
    mkdir -p "$tmp/root" "$tmp/ctl"
    touch "$tmp/opkg.conf"
    ar p "$p" control.tar.gz | tar xzf - -C "$tmp/ctl"
    mod=$(sed -n 's/^Package: enigma2-plugin-softcams-//p' "$tmp/ctl/control")
    dir=$tmp/root/etc/tuxbox/config/${mod%-retuned}
    mkdir -p "$dir"
    case $mod in ncam) prefix=ncam;; *) prefix=oscam;; esac
    printf '%s\n' '[global]' '# The web interface answers only from the local network. To add a password: httpuser and httppwd.' '[webif]' 'httpport = 9999' > "$dir/$prefix.conf"
    printf 'sample\n' > "$dir/$prefix.user"
    printf 'sample\n' > "$dir/.hidden"
    snapshot() {
        (cd "$dir" && find . -type f -print0 | sort -z | xargs -0 sha256sum)
    }
    snapshot > "$tmp/before"
    for action in install upgrade; do
        options=(--force-reinstall)
        if [[ $action = upgrade && $arch = @(cortexa15hf-neon-vfpv4|mips32el) ]]; then
            repo=$HDS_RADACINA/copii-receptor-161/feed-externe-070
            if [ "$arch" = mips32el ]; then repo=$repo-mips; fi
            old=$repo/lucru/$arch/$(basename "$p" | sed "s/\.1_$arch/_$arch/")
            if [ ! -f "$old" ]; then old=$(dirname "$p")/../../$(basename "$old"); fi
            opkg --force-downgrade install "$(realpath "$old")" > "$tmp/down" 2>&1 || { cat "$tmp/down"; exit 1; }
            options=()
        fi
        D=$tmp/root sh "$tmp/ctl/preinst" "$action"
        opkg "${options[@]}" install "$(realpath "$p")" > "$tmp/out" 2>&1 || { cat "$tmp/out"; exit 1; }
        opkg status "enigma2-plugin-softcams-$mod" | grep -Fx "$(grep '^Version: ' "$tmp/ctl/control")" > /dev/null
        D=$tmp/root sh "$tmp/ctl/postinst" configure
        snapshot > "$tmp/after"
        diff -u "$tmp/before" "$tmp/after"
        echo "$arch $mod $action $(sha256sum "$tmp/after" | cut -d' ' -f1)"
    done
done
