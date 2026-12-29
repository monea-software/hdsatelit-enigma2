#!/bin/bash
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# ZTT2112A: builds the small Tailscale and ZeroTier binaries by hand (WSL, outside bitbake), to measure them and to run them
# from /tmp on a receiver before the recipes are built. It only reads the OE build folders. Steps:
#   ./pregateste.sh surse            Go toolchain, Tailscale and ZeroTier sources in $D (default ~/ztt2112a)
#   ./pregateste.sh tailscale        out/ts-{arm,arm64,mipsle,amd64}, one binary with daemon and command
#   ./pregateste.sh zerotier [arh]   out/zt-{arm,mipsel,aarch64}, in the build container (compilers of the finished builds)
# The versions, the feature list and the flags are the ones of the recipes hdsatelit-tailscale and hdsatelit-zerotier.
set -e
D=${HDS_VPN_DIR:-$HOME/ztt2112a}
AICI=$(cd "$(dirname "$0")" && pwd)
GO_VER=1.27.4 TS_VER=1.106.7 ZT_VER=1.16.2
PASTREAZA="osrouter nattraversal udptransport netstack gro advertiseroutes c2n useroutes ipnbus health portmapper bakedroots outboundproxy useexitnode peerapiclient advertiseexitnode peerapiserver"
export PATH=$D/go/bin:/usr/bin:/bin GOTOOLCHAIN=local GOCACHE=$D/gocache GOMODCACHE=$D/gomod GOFLAGS= CGO_ENABLED=0
case "$1" in
surse)
	mkdir -p "$D/out"; cd "$D"
	[ -d go/bin ] || { curl -sSL -o go.tgz "https://dl.google.com/go/go$GO_VER.linux-amd64.tar.gz"; tar xzf go.tgz; }
	[ -d tailscale ] || git clone -q --depth 1 -b "v$TS_VER" https://github.com/tailscale/tailscale.git tailscale
	# a branch has the same name as the tag, and git clone -b takes the branch first: the tag is checked out by its full name
	[ -d zt ] || { git clone -q https://github.com/zerotier/ZeroTierOne.git zt; git -C zt checkout -q "refs/tags/$ZT_VER"
		# the same replacement of the commercial controller as in the recipe
		rm -rf zt/nonfree; mkdir -p zt/nonfree/controller; : > zt/nonfree/controller/PostgreSQL.hpp; : > zt/nonfree/controller/Redis.hpp
		cp "$AICI/../../meta-local/recipes-local/hdsatelit-zerotier/files/fara-controler.hpp" zt/nonfree/controller/EmbeddedNetworkController.hpp
		cat "$AICI"/../../meta-local/recipes-local/hdsatelit-zerotier/files/000*.patch | patch -p1 -d zt; }
	;;
tailscale)
	cd "$D/tailscale"
	T=,$(GOOS= GOARCH= go run ./cmd/featuretags --min),
	for k in $PASTREAZA; do T=${T//,ts_omit_$k,/,}; done
	T=ts_include_cli,$(echo "$T" | sed 's/^,//;s/,$//')
	for a in arm arm64 mipsle amd64; do
		GOOS=linux GOARCH=$a GOARM=7 GOMIPS=softfloat nice go build -p 4 -trimpath -tags "$T" -ldflags \
			"-s -w -X tailscale.com/version.longStamp=$TS_VER-hds -X tailscale.com/version.shortStamp=$TS_VER" -o "../out/ts-$a" ./cmd/tailscaled
		ls -l "../out/ts-$a"
	done
	;;
zerotier)
	shift; cp "$AICI/zerotier-container.sh" "$D/"
	docker run --rm --name hds-ztt2112a -u 1000:1000 -v "$HOME/oe:/oe:ro" -v "$D:/w" --entrypoint /bin/bash \
		hdsatelit/oe-build:5.6 -c "nice bash /w/zerotier-container.sh ${*:-arm mipsel aarch64}"
	;;
*) sed -n '4,11p' "$0"; exit 1 ;;
esac
