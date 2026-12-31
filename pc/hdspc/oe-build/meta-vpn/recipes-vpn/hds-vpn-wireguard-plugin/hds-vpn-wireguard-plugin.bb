# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: MIT
# Image-side dependencies only. No plugin code, profiles or startup hooks.
SUMMARY = "Dependinte pentru pluginul WireGuard separat"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PV = "1.0"
PR = "r0"
PACKAGE_ARCH = "${MACHINE_ARCH}"
INHIBIT_DEFAULT_DEPS = "1"
ALLOW_EMPTY:${PN} = "1"
RDEPENDS:${PN} = "wireguard-tools wireguard-tools-bash-completion openresolv \
    alsa-utils-aplay iptables iptables-modules python3-pillow python3-requests bash iproute2 \
    hds-vpn-nucleu-wireguard hds-vpn-nucleu-firewall"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install[noexec] = "1"
