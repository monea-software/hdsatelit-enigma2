# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hdsatelit-cron (Actualizarea 7 de 0.8.0, 09.12.2026, UNI0912A; AS822, Eduard 21:19: "se repara NEAPARAT in Actualizarea 7"):
# aduce reparatia cron (busybox .hds7, ../busybox/busybox_%.bbappend) si pe receptoarele care au deja 0.8.0. Pachetele busybox
# nu trec printr-o actualizare din meniu (Components/HdsActualizari.py, TIPARE_IMAGINE_NOUA "biblioteci", si scriptul
# feedului), deci busybox .hds7 ajunge numai cu o imagine noua. Pachetul acesta (cerut de enigma2-hdsatelit) duce scriptul
# nou si, pe receptor, la instalare:
# - inlocuieste controlat init-ul propriu .hds6/.hds7, cu o copie pastrata;
# - pune /etc/init.d/busybox-cron (numele OE-Alliance, chemat de pluginuri) ca legatura spre crond, daca lipseste;
# - pune tabelul lui root gol (0600) daca lipseste, ca "crontab -l" / "crontab -e" sa mearga;
# - porneste crond (scriptul nou nu porneste o a doua copie).
# Urmaritorul trimite numai notificari pentru root; crond ramane singurul executant.
# La facerea imaginii ($D) postinst nu face nimic: busybox-cron ia acelasi init.
SUMMARY = "HDSatelit: sarcinile programate ale pluginurilor (crond pornit mereu, tabelul root, busybox-cron)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "1.0"
PR = "r3"
PR:append = ".dab1212a1"

FILESEXTRAPATHS:prepend := "${THISDIR}/../busybox/files:"
SRC_URI = "file://hds-crond file://hds-cron-urmareste.sh"
S = "${UNPACKDIR}"

inherit allarch
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/hdsatelit
    install -m 0755 ${UNPACKDIR}/hds-crond ${D}${datadir}/hdsatelit/hds-crond
    install -m 0755 ${UNPACKDIR}/hds-cron-urmareste.sh ${D}${datadir}/hdsatelit/hds-cron-urmareste.sh
    if grep -q "$(printf '\r')" ${D}${datadir}/hdsatelit/hds-cron-urmareste.sh; then
        bbfatal "hdsatelit-cron: urmaritorul are sfarsit de rand CRLF"
    fi
    if grep -q "$(printf '\r')" ${D}${datadir}/hdsatelit/hds-crond; then
        bbfatal "hdsatelit-cron: hds-crond are sfarsit de rand CRLF"
    fi
    grep -q '^tabel_root() {$' ${D}${datadir}/hdsatelit/hds-crond || bbfatal "hdsatelit-cron: scriptul nu e cel nou (.hds7)"
}

FILES:${PN} = "${datadir}/hdsatelit/hds-crond ${datadir}/hdsatelit/hds-cron-urmareste.sh"
RDEPENDS:${PN} = "busybox-cron python3-core python3-fcntl python3-crypt python3-ctypes"

pkg_postinst:${PN} () {
if [ -n "$D" ]; then
	exit 0
fi
s=/usr/share/hdsatelit/hds-crond
i=/etc/init.d/crond
# Upgrade only known stock scripts, including the detached launcher.
# Normalize line endings for recognition and preserve local edits.
if [ -f "$s" ] && [ -f "$i" ] && python3 -c '
import hashlib, sys
with open(sys.argv[1], "rb") as f:
    h = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
sys.exit(h not in (
    "aa1ed904ee3d08aaeabbb19d5cc4a97fcd4a5d22f0f9c2d611db8785c42f7bf2",
    "d3c1465bf52025f1bf1ef5218903e02fbc788740a7da93569878216d48b945c3",
    "fb1ac1d0f80c7868ac86a229a74b10da54cf60676f064b9bfaba1c6682755906",
    "9a0fdb680d7b77504b8c83b831127fba3579fa90f5afe1cc99ab1645a9e29ef3"))
' "$i"; then
	if [ ! -e "$i.hds-inainte-urmarire" ]; then
		cp -p "$i" "$i.hds-inainte-urmarire" || exit 1
	fi
	cat "$s" > "$i.hds-nou" && chmod 0755 "$i.hds-nou" && mv -f "$i.hds-nou" "$i" || exit 1
fi
if [ -x "$i" ] && [ ! -e /etc/init.d/busybox-cron ] && [ ! -L /etc/init.d/busybox-cron ]; then
	ln -s crond /etc/init.d/busybox-cron
fi
mkdir -p /etc/cron/crontabs
chmod 0700 /etc/cron/crontabs
if [ ! -e /etc/cron/crontabs/root ] && [ ! -L /etc/cron/crontabs/root ]; then
	(umask 077; set -C; : > /etc/cron/crontabs/root)
fi
if [ -x "$i" ] && grep -q '^tabel_root() {$' "$i" 2>/dev/null; then
	"$i" start > /dev/null 2>&1 || true
fi
exit 0
}
