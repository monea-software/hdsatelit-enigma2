#!/bin/bash
# Overlay only the supplied IPKs on the latest index. Other packages stay in place.
set -euo pipefail
dest=$(realpath "$1")
arch=$(basename "$dest")
cd "$dest"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
base=$work/base
case "$arch" in
    aarch64)
        cp $HDS_RADACINA/copii-receptor-161/feed-externe-070-aarch64/lucru/aarch64/Packages "$base" ;;
    sh4|mips32el-nf)
        : > "$base" ;;
    cortexa15hf-neon-vfpv4|cortexa7hf-vfp|mips32el)
        gzip -dc "../$arch.gz" > "$base" ;;
    *) exit 2 ;;
esac
for f in *.ipk; do
    ar p "$f" control.tar.gz | tar xzO ./control > "$work/ctrl"
    pn=$(sed -n 's/^Package: //p' "$work/ctrl")
    grep -Fxq "Architecture: $arch" "$work/ctrl"
    case "$pn" in
        enigma2-plugin-softcams-ncam) ver=1:15.8+git11027+ae16635-r2 ;;
        enigma2-plugin-softcams-oscam-smod) ver=11720.798+git2389+01bc9cd-r5 ;;
        enigma2-plugin-softcams-oscam) ver=2.26.12.12052.802-r5 ;;
        enigma2-plugin-softcams-oscam-emu) ver=2.26.12.12049.802-r5 ;;
        enigma2-plugin-softcams-oscam-retuned) ver=2.26.12.12052.802-r6 ;;
        pcsc-lite-lib) ver=$(sed -n 's/^Version: //p' "$work/ctrl") ;;
        *) exit 2 ;;
    esac
    case "$arch" in mips32el|cortexa15hf-neon-vfpv4) ver=$ver.1 ;; esac
    grep -Fxq "Version: $ver" "$work/ctrl"
    test "$f" = "${pn}_${ver#*:}_${arch}.ipk"
    echo "$pn" >> "$work/names"
    {
        sed '/^$/d' "$work/ctrl"
        printf 'Filename: %s\nSize: %s\nMD5Sum: %s\nSHA256sum: %s\n\n' "$f" "$(stat -c %s "$f")" \
            "$(md5sum "$f" | cut -d' ' -f1)" "$(sha256sum "$f" | cut -d' ' -f1)"
    } >> "$work/new"
done
test "$(sort -u "$work/names" | wc -l)" = "$(wc -l < "$work/names")"
if [ "$arch" = aarch64 ] && ! grep -Fxq enigma2-plugin-softcams-ncam "$work/names"; then
    echo enigma2-plugin-softcams-ncam >> "$work/names"
fi
awk 'NR==FNR {skip[$1]=1;next} !($2 in skip) {print $0 "\n"}' "$work/names" RS='' "$base" > "$work/rest"
cat "$work/rest" "$work/new" > Packages
gzip -n -9c Packages > Packages.gz
sha256sum *.ipk Packages Packages.gz > "../$arch.sha256"
