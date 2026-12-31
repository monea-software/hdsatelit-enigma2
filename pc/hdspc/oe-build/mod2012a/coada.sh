#!/bin/bash
# Called only by CNS0412A. --check prepares and validates an isolated layer without running a build.
set -eo pipefail
arch=$1
case "$arch" in
    cortexa7hf-vfp) machine=zgemmah82hplus ;;
    mips32el-nf) machine=dm800-usb ;;
    sh4) machine=gis8120 ;;
    aarch64) machine=dreamtwo ;;
    *) exit 2 ;;
esac
u=$HDS_RADACINA/hdsatelit-unelte
o=receptor/imagine-hdsatelit/oe-build
r=$u/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013/STU2112A/mod2012a
here=$(cd "$(dirname "$0")" && pwd)
base=$HOME/oe/build-enviroment-60
old=$base/builds/hds070/$machine
ml=$(sed -n 's|^BBLAYERS = "/oe/\([^ ]*\).*|\1|p' "$old/conf/bblayers.conf")
su=$(awk '/^unelte /{print $2}' "$HOME/oe/$ml/SURSA-60.txt")
grep -q '^imagine 06e01992ff' "$HOME/oe/$ml/SURSA-60.txt"
skin=$HOME/hds/skin-060/$su/usr
test -d "$skin"
check=false
if [ "$2" = --check ]; then check=true; else
    test "$2" = --cns
    z=("$u/receptor/ZAVOR-BITBAKE.txt" "$u/receptor/ZAVOR-BITBAKE-2.txt")
    for f in "${z[@]}"; do tail -1 "$f" | grep -q '^liber' || exit 5; done
    if pgrep -f 'bin/bitbak[e]|bitbake-serve[r]|bitbake-worke[r]' >/dev/null; then exit 5; fi
    release() {
        for f in "${z[@]}"; do
            if tail -1 "$f" | grep -q "MOD2012A $arch $$"; then
                echo "liber $(date +%H:%M) MOD2012A $arch" >> "$f"
            fi
        done
    }
    trap release EXIT
    for f in "${z[@]}"; do echo "ocupat $(date +%H:%M) MOD2012A $arch $$" >> "$f"; done
fi
build=$(mktemp -d "$base/builds/mod2012a-$arch.XXXXXX")
cleanup() {
    if ! $check; then release; fi
    case "$build" in "$base"/builds/mod2012a-"$arch".??????) rm -rf "$build" ;; esac
}
trap cleanup EXIT
wd=/oe/build-enviroment-60/builds/$(basename "$build")
cd "$build"
mkdir -p conf layer/conf
cp "$old/env.source" .
cp "$old/conf/site.conf" conf/
sed "s|^BBLAYERS = \"\\(.*\\)\"$|BBLAYERS = \"\\1 $wd/layer\"|" "$old/conf/bblayers.conf" > conf/bblayers.conf
grep -q "$wd/layer" conf/bblayers.conf
sed "s|^TOPDIR = .*|TOPDIR = \"$wd\"|" "$old/conf/local.conf" > conf/local.conf
echo 'TMPDIR = "${TOPDIR}/tmp"' >> conf/local.conf
cp "$here/versiuni.conf" .
cat > layer/conf/layer.conf <<'LAYER'
BBPATH .= ":${LAYERDIR}"
BBFILES += "${LAYERDIR}/recipes-acces/*/*.bb"
BBFILE_COLLECTIONS += "mod2012a"
BBFILE_PATTERN_mod2012a := "^${LAYERDIR}/"
BBFILE_PRIORITY_mod2012a = "50"
LAYERSERIES_COMPAT_mod2012a = "blacksail"
LAYER
# STU2112A: the OSCam family and NCam from stu2112-082-feed (the recipes of the image layer), with their start scripts and helpers.
git -C "$u" archive "32aceb20a37ac134bdb67f3240e4dfbb05880707:$o/meta-pluginuri-externe" \
    recipes-acces/{oscam,oscam-retuned,hds-acces,ncam,files} | tar xf - -C layer
# OSCam-SMOD as MOD2012A fixed it.
git -C "$u" archive "b0b5ae408c4d97aec424caaa53f4e39e1136f0bf:$o/meta-pluginuri-externe" \
    recipes-acces/oscam-smod | tar xf - -C layer
a=layer/recipes-acces
bash "$here/config.sh" "$a/oscam/oscam-comun.inc" "$a"/{oscam-smod,ncam}/*.bb
mods=(ncam oscam oscam-emu oscam-retuned oscam-smod)
# OSCam-SMOD for aarch64 is already in R/MOD2012A/feed-070.
if [ "$arch" = aarch64 ]; then mods=(ncam oscam oscam-emu oscam-retuned); fi
targets=()
for m in "${mods[@]}"; do targets+=("enigma2-plugin-softcams-$m"); done
if $check; then
    echo "$arch $machine $su ${targets[*]}"
    exit 0
fi
# Reuse the machine settings and shared cache, never its TMPDIR.
docker run --rm --name "hds-oe60-mod2012a-$$" -u 1000:1000 --cpus=12 --memory=22g --memory-swap=22g \
    -e BB_NUMBER_THREADS=6 -e PARALLEL_MAKE="-j 8" -v "$HOME/oe":/oe \
    -v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro -v "$skin":/hds/skin:ro \
    -w "$wd" hdsatelit/oe-build:5.6 nice -n 19 ionice -c 3 bash -lc \
    ". ./env.source && bitbake -R $wd/versiuni.conf ${targets[*]}"
dest=$r/feed-070/$arch
mkdir -p "$dest"
shopt -s nullglob
for pn in "${targets[@]}"; do
    files=(tmp/deploy/ipk/"$arch"/"$pn"_*_"$arch".ipk)
    test "${#files[@]}" = 1
    cp "${files[0]}" "$dest/"
done
if [[ $arch = sh4 || $arch = mips32el-nf ]]; then
    cp tmp/deploy/ipk/"$arch"/pcsc-lite-lib_*.ipk "$dest/"
fi
bash "$here/proba.sh" "$dest"/enigma2-plugin-softcams-*.ipk > "$r/probe-$arch.log"
bash "$here/index.sh" "$dest"
echo "$dest/Packages.gz"
