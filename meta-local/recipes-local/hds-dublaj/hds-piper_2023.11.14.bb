SUMMARY = "Piper cu biblioteci private pentru sinteza locala"
LICENSE = "MIT & GPL-3.0-or-later"
COMPATIBLE_HOST = "(arm|aarch64).*-linux"
PIPER_ARCH:arm = "armv7l"
PIPER_ARCH:aarch64 = "aarch64"
PIPER_SHA:arm = "c6946fcd57c705ed1d4666ea880f80ba0bbbd14de62ecbdd13460baf3bac8e37"
PIPER_SHA:aarch64 = "fea0fd2d87c54dbc7078d0f878289f404bd4d6eea6e7444a77835d1537ab88eb"
SRC_URI = "https://github.com/rhasspy/piper/releases/download/${PV}-2/piper_linux_${PIPER_ARCH}.tar.gz;name=program;downloadfilename=piper-${PV}-${PIPER_ARCH}.tar.gz \
           https://raw.githubusercontent.com/rhasspy/piper/${PV}-2/LICENSE.md;name=lic;downloadfilename=piper-${PV}-LICENSE.md"
SRC_URI[program.sha256sum] = "${PIPER_SHA}"
SRC_URI[lic.sha256sum] = "4cd71dece7037f1d6d93cce7570c57ab75ea9ac566fd4990be2f3ab08d15b47f"
S = "${UNPACKDIR}"
LIC_FILES_CHKSUM = "file://piper-${PV}-LICENSE.md;md5=4b44211737a971d70fc946bdaeefab65"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${libdir}/hds-piper
    cp -R --no-preserve=ownership ${S}/piper/. ${D}${libdir}/hds-piper/
}
FILES:${PN} = "${libdir}/hds-piper"
PRIVATE_LIBS = "libpiper_phonemize.so.1 libespeak-ng.so.1 libonnxruntime.so.1.14.1"
RDEPENDS:${PN} = "libstdc++ libgcc"
INSANE_SKIP:${PN} = "already-stripped dev-so file-rdeps"
