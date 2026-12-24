# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DMO2012A (20.12.2026): Dreambox DM8000HD (bcm7400) has no proprietary EGL/GLES either; same recipe as DSE0512A on DM800SE
# (and DHD0412A on DM500HD), with the dm8000 override. Everything under :dm8000 or a MACHINE condition.
# The board has no proprietary EGL/GLES provider. WebKit keeps CPU rendering,
# and Mesa gives the build APIs and the package aliases it needs.
PACKAGE_ARCH:class-target:dm8000 = "${MACHINE_ARCH}"
PR:append:class-target:dm8000 = ".dmo1"
ANY_OF_DISTRO_FEATURES:dm8000 = ""
PACKAGECONFIG:class-target:dm8000 = "opengl egl gles gallium zlib"
GALLIUMDRIVERS:dm8000 = "softpipe"
VULKAN_DRIVERS:dm8000 = ""
PLATFORMS:dm8000 = ""
RPROVIDES:libegl-mesa:append:dm8000 = " virtual-egl"
RPROVIDES:libgles2-mesa:append:dm8000 = " virtual-libgles2"

# OE-Alliance keeps only the Mesa headers, expecting SoC libraries.
# On this board we also keep the software implementation built by Mesa.
python () {
    if d.getVar('MACHINE') == 'dm8000' and 'class-target' in (d.getVar('OVERRIDES') or '').split(':'):
        d.setVar('PROVIDES', (d.getVar('PROVIDES') or '') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_dm8000_mesa_install')
}

hds_dm8000_mesa_install[dirs] = "${B}"
hds_dm8000_mesa_install() {
    # MOD0512A (05.12.2026): from ${B} (the postfunc does not get the task dirs; meson install needs the build directory),
    # into a separate folder, and into ${D} only the libraries removed by the OE-Alliance bbappend, so that what the
    # do_install:append functions did stays (eglplatform.h patched by OE-core for no X11)
    cd ${B}
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    meson install --destdir ${WORKDIR}/hds-mesa-biblioteci --no-rebuild
    for b in ${WORKDIR}/hds-mesa-biblioteci${libdir}/libEGL.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv1_CM.so* \
             ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv2.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libgbm.so*; do
        [ -e "$b" ] || [ -L "$b" ] || continue
        cp -P "$b" ${D}${libdir}/
    done
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    test -e ${D}${libdir}/libEGL.so || bbfatal "DM8000: biblioteca EGL software lipseste"
    test -e ${D}${libdir}/libGLESv2.so || bbfatal "DM8000: biblioteca GLES software lipseste"
}
