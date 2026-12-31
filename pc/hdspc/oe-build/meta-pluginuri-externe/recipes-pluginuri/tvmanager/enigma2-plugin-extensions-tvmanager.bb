SUMMARY = "tvManager by OwnerPlugins"
DESCRIPTION = "External GPL plugin, compiled from its pinned public source."
HOMEPAGE = "https://github.com/OwnerPlugins/tvManager"
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=1ebbd3e34237af26da5dc08a4e440464"

SRC_URI = "git://github.com/OwnerPlugins/tvManager.git;protocol=https;branch=main \
           file://0001-hds-actualizare-din-pachete.patch \
           file://hds-traduceri-utf8.py"
SRCREV = "12b95d903a5e82867e0862450209f08d3bd35728"
PV = "3.7+git${SRCPV}"
PR = "r2"

inherit allarch python3native
DEPENDS = "gettext-native"
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core python3-codecs python3-compression python3-datetime \
                  python3-fcntl python3-misc python3-json python3-netclient python3-requests \
                  python3-shell python3-six python3-threading python3-twisted-core \
                  python3-urllib3 python3-xml wget ca-certificates"

do_configure[noexec] = "1"
python hds_tvmanager_linii() {
    from pathlib import Path
    p = Path(d.getVar("S")) / "usr/lib/enigma2/python/Plugins/Extensions/tvManager/plugin.py"
    p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n'))
}
do_patch[prefuncs] += "hds_tvmanager_linii"

do_compile() {
    # Cataloagele si bytecode-ul se refac din sursa fixata, inclusiv cand autorul le-a pus in git.
    find ${S}/usr/lib/enigma2/python/Plugins/Extensions/tvManager -type f \( -name '*.pyc' -o -name '*.mo' \) -delete
    ${PYTHON} ${UNPACKDIR}/hds-traduceri-utf8.py \
        ${S}/usr/lib/enigma2/python/Plugins/Extensions/tvManager/locale
    ${PYTHON} -m compileall -q -b --invalidation-mode=checked-hash \
        -d ${libdir}/enigma2/python/Plugins/Extensions/tvManager \
        ${S}/usr/lib/enigma2/python/Plugins/Extensions/tvManager
    find ${S}/usr/lib/enigma2/python/Plugins/Extensions/tvManager/locale -type f -name '*.po' | while IFS= read -r po; do
        msgfmt -o "$(dirname "$po")/tvManager.mo" "$po" || exit 1
    done
}

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions/tvManager
    cp -R ${S}/usr/lib/enigma2/python/Plugins/Extensions/tvManager/. \
        ${D}${libdir}/enigma2/python/Plugins/Extensions/tvManager/
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/COPYING
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/tvManager ${datadir}/licenses/${PN}"
