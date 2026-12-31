# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCP1312A 15.12 (Eduard, NOTA 12:43: ce au receptoarele are si PC-ul): navigatorul (hds-navigator, WPE WebKit; si HbbTV) cere virtual/egl si
# virtual/libgles2, pe care HD Satelit OS (hdspc) nu le avea. Ca la DM800 (recipes-dm800/mesa, DMC0812A): Mesa softpipe da API-urile EGL/GLES,
# WebKit randeaza pe procesor; fara LLVM (llvmpipe/iris/radeonsi = PENTRU 0.8.2). Totul sub :hdspc sau sub conditia pe MACHINE.
# Placa nu are un furnizor EGL/GLES proprietar. WebKit pastreaza randarea CPU,
# iar Mesa ofera API-urile de construire si aliasurile de pachet cerute.
PACKAGE_ARCH:class-target:hdspc = "${MACHINE_ARCH}"
PR:append:class-target:hdspc = ".pcp1"
ANY_OF_DISTRO_FEATURES:hdspc = ""
PACKAGECONFIG:class-target:hdspc = "opengl egl gles gallium zlib"
GALLIUMDRIVERS:hdspc = "softpipe"
VULKAN_DRIVERS:hdspc = ""
PLATFORMS:hdspc = ""
RPROVIDES:libegl-mesa:append:hdspc = " virtual-egl"
RPROVIDES:libgles2-mesa:append:hdspc = " virtual-libgles2"

# OE-Alliance pastreaza din Mesa numai antetele, asteptand bibliotecile SoC.
# Pe aceasta placa pastram si implementarea software construita de Mesa.
python () {
    if d.getVar('MACHINE') == 'hdspc' and 'class-target' in (d.getVar('OVERRIDES') or '').split(':'):
        d.setVar('PROVIDES', (d.getVar('PROVIDES') or '') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_hdspc_mesa_install')
}

hds_hdspc_mesa_install[dirs] = "${B}"
hds_hdspc_mesa_install() {
    # MOD0512A (05.12.2026): din ${B} (postfunctia nu primeste dirs-ul sarcinii; meson install cere directorul de
    # constructie), intr-un dosar separat, si in ${D} numai bibliotecile sterse de bbappend-ul OE-Alliance, ca sa ramana
    # ce au facut do_install:append-urile (eglplatform.h peticit de OE-core pentru fara X11)
    cd ${B}
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    meson install --destdir ${WORKDIR}/hds-mesa-biblioteci --no-rebuild
    for b in ${WORKDIR}/hds-mesa-biblioteci${libdir}/libEGL.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv1_CM.so* \
             ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv2.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libgbm.so*; do
        [ -e "$b" ] || [ -L "$b" ] || continue
        cp -P "$b" ${D}${libdir}/
    done
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    test -e ${D}${libdir}/libEGL.so || bbfatal "HD Satelit OS: biblioteca EGL software lipseste"
    test -e ${D}${libdir}/libGLESv2.so || bbfatal "HD Satelit OS: biblioteca GLES software lipseste"
}
