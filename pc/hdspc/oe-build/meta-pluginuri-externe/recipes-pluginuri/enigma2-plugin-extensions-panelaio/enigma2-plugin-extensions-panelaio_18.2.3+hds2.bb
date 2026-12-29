# TODO 22.11 17:55 si 20:02, AIO1012A: editia autorului 18.2.3+hds2-r1.
# PR #1 este inca deschis: pastram numai garda ecranului si impachetarea HDS
# care lipsesc din pre-release. Nicio unealta descarcata nu ruleaza la constructie.
# Cele 25 de suprapuneri sunt exact fisierele publicate de autor, ancorate SHA256;
# celelalte 525 de fisiere vin nemodificate din commitul fixat.
SUMMARY = "AIO Panel ${PV} (HD Satelit edition)"
DESCRIPTION = "AIO Panel by Pawel Pawelek / AIO Team, author's HD Satelit pre-release 18.2.3+hds2-r1. Includes the existing HD Satelit closed-screen guard and package-owned validation, still absent from upstream PR 1."
HOMEPAGE = "https://github.com/OliOli2013/PanelAIO-Plugin"
MAINTAINER = "Paweł Pawełek <aio-iptv@wp.pl>"
SECTION = "systemplugins"
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=1ebbd3e34237af26da5dc08a4e440464"

SRC_URI = "git://github.com/OliOli2013/PanelAIO-Plugin.git;protocol=https;nobranch=1;tag=18.2.3+hds2-r1;destsuffix=aio \
           file://baza-18.2.3.json \
           file://editia-autor-18.2.3-hds2-r1.tar;unpack=0 \
           file://editia-autor-18.2.3.sha256 \
           file://runtime-18.2.3-hds.sha256 \
           file://pregateste-editie.py \
           file://hds-garda-ecran-inchis.py \
           "
SRCREV = "293044e274ddc3ba1defa3de8d820557cb41ae36"
PE = "1"
PV = "18.2.3+hds2"
# r1 este al autorului; hds1 identifica distinct protectiile locale pastrate.
PR = "r1.hds1"
S = "${UNPACKDIR}/aio"
B = "${WORKDIR}/hds"
INHIBIT_DEFAULT_DEPS = "1"
inherit python3native
PACKAGE_ARCH = "${TUNE_PKGARCH}"
python package_setup_pkgv() {
    pass
}
PACKAGE_ADD_METADATA_IPK = "X-AIO-Edition: hdsatelit"
do_configure[noexec] = "1"

do_compile() {
    rm -rf ${B}/editie
    ${PYTHON} ${UNPACKDIR}/pregateste-editie.py ${S} ${UNPACKDIR} ${B}/editie \
        || bbfatal "editia autorului sau garda locala nu corespunde auditului"
}

AIODIR = "${libdir}/enigma2/python/Plugins/SystemPlugins/PanelAIO"
do_install() {
    install -d ${D}${AIODIR}
    cp -r ${B}/editie/. ${D}${AIODIR}/
    rm -rf ${D}${AIODIR}/control
    find ${D}${AIODIR} -type d -exec chmod 0755 {} +
    find ${D}${AIODIR} -type f -exec chmod 0644 {} +
    find ${D}${AIODIR} -type f -name '*.sh' -exec chmod 0755 {} +
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE
}
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
PACKAGES = "${PN}"
FILES:${PN} = "${AIODIR} ${datadir}/licenses/${PN}"
RPROVIDES:${PN} = "enigma2-plugin-systemplugins-panelaio"
RREPLACES:${PN} = "enigma2-plugin-systemplugins-panelaio"
RCONFLICTS:${PN} = "enigma2-plugin-systemplugins-panelaio"
RDEPENDS:${PN} = "enigma2-hdsatelit"

pkg_preinst:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
set -u
DST=/usr/lib/enigma2/python/Plugins/SystemPlugins/PanelAIO
FREE=$(df -Pk /usr/lib/enigma2/python/Plugins | awk 'NR==2 {print $4; exit}')
case "$FREE" in ''|*[!0-9]*) exit 1 ;; esac
[ "$FREE" -ge 14336 ] || { echo "AIO Panel: insufficient free space (14 MiB)." >&2; exit 1; }
if [ -d "$DST" ]; then
    find "$DST" -type d -name __pycache__ -exec rm -rf {} \; 2>/dev/null || true
    find "$DST" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
fi
exit 0
}

pkg_postinst:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
set -eu
DST=/usr/lib/enigma2/python/Plugins/SystemPlugins/PanelAIO
OLD=/usr/lib/enigma2/python/Plugins/Extensions/PanelAIO
LOGDIR=/tmp/PanelAIO/logs
mkdir -p "$LOGDIR"
LOG=$LOGDIR/postinst.log
: > "$LOG"
[ "$(cat "$DST/version.txt")" = "18.2.3" ] || exit 1
grep -Fq 'AIO Panel 18.2.3' "$DST/BUILD_ID.txt" || exit 1
python3 - "$DST" >> "$LOG" 2>&1 <<'HDS_PY'
import os, sys
root = sys.argv[1]
manifest = os.path.join(root, 'core/hds-package-files.txt')
count = 0
with open(manifest, encoding='utf-8') as stream:
    names = [line.rstrip('\n') for line in stream]
for name in names:
    if not name or os.path.isabs(name) or '..' in name.split('/'):
        raise ValueError('Invalid owned path')
    path = os.path.join(root, name)
    if not os.path.isfile(path) or os.path.islink(path):
        raise ValueError('Missing owned file: '+name)
    if name.endswith('.py'):
        with open(path, 'rb') as stream:
            compile(stream.read(), name, 'exec')
        count += 1
print('OK: owned Python syntax verified:', count)
HDS_PY
while IFS= read -r name; do
    case "$name" in *.sh) /bin/sh -n "$DST/$name" >> "$LOG" 2>&1 || exit 1 ;; esac
done < "$DST/core/hds-package-files.txt"
python3 "$DST/core/selftest.py" "$DST" >> "$LOG" 2>&1 || exit 1
if [ -L "$OLD" ] || [ -d "$OLD" ]; then
    mkdir -p /var/backups
    BACKUP=$(mktemp -d /var/backups/panelaio-legacy.XXXXXX)
    mv "$OLD" "$BACKUP/PanelAIO"
fi
exit 0
}

pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
rm -rf /tmp/PanelAIO/locks /tmp/PanelAIO/.deps_ok 2>/dev/null || true
rm -f /tmp/aio_panel_postinst.log /tmp/PanelAIO/logs/postinst.log 2>/dev/null || true
exit 0
}
