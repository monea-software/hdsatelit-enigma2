# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Tailscale built by us, small (ZTT2112A, 21.12.2026, Eduard 21:13: „ZeroTier si Tailscale sa fie si astea in 0.8.2”): one binary with
# the daemon and the command, 17.5 MB (4.5 MB with UPX) instead of the 67 MB of the two original binaries, so it fits in the image.
#   kept (HDS_TS_PASTREAZA): the network itself (osrouter, nattraversal, udptransport, portmapper), userspace networking
#     (netstack: subnet router without iptables, which the HiSilicon 4.4 kernels do not have, and receivers without /dev/net/tun),
#     subnet and exit node routes, health, the ipn bus the command uses, the LetsEncrypt roots;
#   left out: logtail (no logs sent anywhere), dns (/etc/resolv.conf stays with the receiver and with Components/HdsVpn.py),
#     iptables, ssh, taildrop, serve, webclient, clientupdate, cloud and desktop parts.
# Go: the official toolchain, because go.mod asks for 1.27.4 and OE 6.0 has 1.27.3; pure Go (CGO_ENABLED=0), so no cross compiler
# is needed. Go has no sh4 port: those receivers have only hdsatelit-zerotier.
SUMMARY = "Tailscale client, small build, off until the user turns it on"
HOMEPAGE = "https://tailscale.com/"
SECTION = "net"
LICENSE = "BSD-3-Clause & BSD-2-Clause & MIT & Apache-2.0"
LIC_FILES_CHKSUM = "file://LICENSE;md5=cadeae10a8856ddfdb129866b75b33e3 \
    file://${UNPACKDIR}/licente-module.txt;md5=aa9702a65879815b009a32954f6782fa"
PR = "r0"
COMPATIBLE_HOST = "(arm|aarch64|mipsel)-.*-linux"

HDS_GO = "1.27.4"
SRC_URI = "git://github.com/tailscale/tailscale.git;protocol=https;branch=release-branch/1.106;name=tailscale;destsuffix=tailscale-src \
    https://dl.google.com/go/go${HDS_GO}.linux-amd64.tar.gz;name=go;subdir=go-gata \
    file://hds-tailscale.init \
    file://licente-module.txt"
SRCREV_tailscale = "d2641f8fb86254fe12d145ff57e6846603ef0257"
SRCREV_FORMAT = "tailscale"
SRC_URI[go.sha256sum] = "7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840"
require hdsatelit-tailscale-go-mods.inc
S = "${UNPACKDIR}/tailscale-src"
B = "${WORKDIR}/build"

# UPX only where the root is an ext4 of fixed size (4.5 MB instead of 17.5; measured on ZGEMMA H8.2H Plus: start 1.7 s instead of
# 0.1 s, 20 MB of memory instead of 18.7). On MIPS the root is UBIFS, which compresses by itself.
HDS_TS_UPX = "${@'1' if d.getVar('TARGET_ARCH') in ('arm', 'aarch64') else '0'}"
DEPENDS = "${@'upx-native' if d.getVar('HDS_TS_UPX') == '1' else ''}"
INHIBIT_DEFAULT_DEPS = "1"
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
INSANE_SKIP:${PN} = "already-stripped ldflags textrel"

inherit update-rc.d
INITSCRIPT_NAME = "hds-tailscale"
INITSCRIPT_PARAMS = "start 80 2 3 4 5 . stop 20 0 1 6 ."
RRECOMMENDS:${PN} = "kernel-module-tun"
RCONFLICTS:${PN} = "tailscale tailscaled"

HDS_TS_PASTREAZA = "osrouter nattraversal udptransport portmapper netstack gro advertiseroutes useroutes advertiseexitnode useexitnode \
    c2n peerapiclient peerapiserver ipnbus health bakedroots outboundproxy"
HDS_TS_GOARCH = "${@{'arm': 'arm', 'aarch64': 'arm64', 'mipsel': 'mipsle'}.get(d.getVar('TARGET_ARCH'), 'none')}"
HDS_TS_PARALEL = "${@oe.utils.parallel_make_argument(d, '-p %d')}"

do_configure[noexec] = "1"
do_compile[dirs] = "${B}"
do_compile() {
    export PATH="${UNPACKDIR}/go-gata/go/bin:$PATH"
    export GOROOT="${UNPACKDIR}/go-gata/go" GOTOOLCHAIN=local GOENV=off GOWORK=off GOFLAGS=-modcacherw
    export GOMODCACHE="${UNPACKDIR}/pkg/mod" GOCACHE="${B}/cache" GOTMPDIR="${B}" GOPROXY=off CGO_ENABLED=0
    unset CC CXX CFLAGS CXXFLAGS LDFLAGS GOOS GOARCH
    # go does not write again a binary it considers up to date, and upx refuses one that is already packed
    rm -f ${B}/tailscaled
    cd ${S}
    etichete=",$(go run ./cmd/featuretags --min),"
    for f in ${HDS_TS_PASTREAZA}; do
        case "$etichete" in
        *,ts_omit_$f,*) etichete="$(echo "$etichete" | sed "s/,ts_omit_$f,/,/")" ;;
        *) bbfatal "tailscale: the feature $f does not exist in ${PV}" ;;
        esac
    done
    etichete="ts_include_cli$(echo "$etichete" | sed 's/,$//')"
    GOOS=linux GOARCH=${HDS_TS_GOARCH} GOARM=7 GOMIPS=softfloat go build ${HDS_TS_PARALEL} -trimpath -tags "$etichete" \
        -ldflags "-s -w -X tailscale.com/version.longStamp=${PV}-hds -X tailscale.com/version.shortStamp=${PV}" \
        -o ${B}/tailscaled ./cmd/tailscaled
    if [ "${HDS_TS_UPX}" = 1 ]; then
        upx --lzma -q ${B}/tailscaled
        upx -t -q ${B}/tailscaled
    fi
}

do_install() {
    install -d ${D}${bindir} ${D}${sbindir} ${D}${sysconfdir}/init.d
    install -m 0755 ${B}/tailscaled ${D}${sbindir}/tailscaled
    ln -s ../sbin/tailscaled ${D}${bindir}/tailscale
    install -m 0755 ${UNPACKDIR}/hds-tailscale.init ${D}${sysconfdir}/init.d/hds-tailscale
}
