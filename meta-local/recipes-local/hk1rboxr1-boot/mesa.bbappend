# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: like HD Satelit OS (PCP1312A) and DM800: the HK1 RBOX R1 gets the EGL/GLES APIs for the browser from Mesa
# softpipe (WebKit draws on the CPU); OE-Alliance keeps only the Mesa headers and waits for SoC libraries, which a Rockchip
# box does not have. Lima (Mali-450 of the RK3328) is for 0.8.2. Everything under :hk1rboxr1 or the MACHINE condition.
PACKAGE_ARCH:class-target:hk1rboxr1 = "${MACHINE_ARCH}"
PR:append:class-target:hk1rboxr1 = ".rbx1"
ANY_OF_DISTRO_FEATURES:hk1rboxr1 = ""
PACKAGECONFIG:class-target:hk1rboxr1 = "opengl egl gles gbm gallium zlib"
GALLIUMDRIVERS:hk1rboxr1 = "softpipe"
VULKAN_DRIVERS:hk1rboxr1 = ""
PLATFORMS:hk1rboxr1 = ""
RPROVIDES:libegl-mesa:append:hk1rboxr1 = " virtual-egl"
RPROVIDES:libgles2-mesa:append:hk1rboxr1 = " virtual-libgles2"

python () {
    if d.getVar('MACHINE') == 'hk1rboxr1' and 'class-target' in (d.getVar('OVERRIDES') or '').split(':'):
        d.setVar('PROVIDES', (d.getVar('PROVIDES') or '') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_hk1rboxr1_mesa_install')
}

hds_hk1rboxr1_mesa_install[dirs] = "${B}"
hds_hk1rboxr1_mesa_install() {
    # put back the libraries removed by the OE-Alliance bbappend, from a separate meson install of ${B}
    cd ${B}
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    meson install --destdir ${WORKDIR}/hds-mesa-biblioteci --no-rebuild
    for b in ${WORKDIR}/hds-mesa-biblioteci${libdir}/libEGL.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv1_CM.so* \
             ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv2.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libgbm.so*; do
        [ -e "$b" ] || [ -L "$b" ] || continue
        cp -P "$b" ${D}${libdir}/
    done
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    test -e ${D}${libdir}/libEGL.so || bbfatal "HK1 RBOX R1: the software EGL library is missing"
    test -e ${D}${libdir}/libGLESv2.so || bbfatal "HK1 RBOX R1: the software GLES library is missing"
}
