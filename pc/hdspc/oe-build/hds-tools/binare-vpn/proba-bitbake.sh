#!/bin/bash
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# ZTT2112A: builds only the two recipes with the real bitbake, in private folders (builds/ztt2112a/<model>, meta-local-ztt2112a-<model>),
# without touching the folders of the build queue. The compilers come from the shared sstate cache.
#   HDS_MEDIU=build-enviroment-sm1-60 ./proba-bitbake.sh hk1box       the AArch64 environment
#   ./proba-bitbake.sh zgemmah8se-082 [bitbake arguments]     the model = a finished folder of builds/hds070 (its conf and layer are copied)
set -e
AICI=$(cd "$(dirname "$0")" && pwd); STRAT=$(cd "$AICI/../../meta-local" && pwd)
M=$1; shift; E=${HDS_MEDIU:-build-enviroment-60}; W=$HOME/oe/$E; N=ztt2112a-$M; T=$W/builds/ztt2112a/$M
rm -rf "$W/meta-local-$N"; cp -a "$W/meta-local-hds-$M" "$W/meta-local-$N"
rm -rf "$W/meta-local-$N/recipes-local/hdsatelit-tailscale" "$W/meta-local-$N/recipes-local/hdsatelit-zerotier"
cp -r "$STRAT/recipes-local/hdsatelit-tailscale" "$STRAT/recipes-local/hdsatelit-zerotier" "$W/meta-local-$N/recipes-local/"
# The layer of a build folder is adapted for OE 6.0, so the two shared files get only the change of this branch, as a patch.
case "$M" in *-082) sed 's/\r$//' "$AICI/strat.patch" | patch -s -p5 -d "$W/meta-local-$N" ;; esac
mkdir -p "$T/conf"; cp "$W/builds/hds070/$M/env.source" "$T/"
for f in bblayers.conf local.conf openatv.conf; do
	sed "s#builds/hds070/$M#builds/ztt2112a/$M#g;s#meta-local-hds-$M #meta-local-$N #" "$W/builds/hds070/$M/conf/$f" > "$T/conf/$f"
done
ln -sfn ../../../../site.conf "$T/conf/site.conf"
sed -i 's/ hds-smoke / /' "$T/conf/local.conf"
# the skin is only needed for parsing: any exported copy is good
SK=$(ls -dt "$HOME"/hds/skin-060/*/usr | head -1)
docker run --rm --name "hds-$N-$$" -u 1000:1000 --cpus=6 --memory=6g --memory-swap=6g -v "$HOME/oe":/oe -v "$SK":/hds/skin:ro \
	-v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro \
	-w "/oe/$E/builds/ztt2112a/$M" hdsatelit/oe-build:5.6 nice -n 10 bash -lc ". ./env.source && bitbake ${*:-hdsatelit-zerotier hdsatelit-tailscale}"
