# DSE0512A (05.12.2026): copia retetei DHD0412A pentru DM500HD (acelasi SoC BCM7405 ca DM800SE V1, fara EGL/GLES
# proprietar; DMD0312A face la fel pe DM800SE V2). Totul sub :dm800se sau sub conditia pe MACHINE.
# Placa nu are un furnizor EGL/GLES proprietar. WebKit pastreaza randarea CPU,
# iar Mesa ofera API-urile de construire si aliasurile de pachet cerute.
PACKAGE_ARCH:class-target:dm800se = "${MACHINE_ARCH}"
PR:append:class-target:dm800se = ".dse1"
ANY_OF_DISTRO_FEATURES:dm800se = ""
PACKAGECONFIG:class-target:dm800se = "opengl egl gles gallium zlib"
GALLIUMDRIVERS:dm800se = "softpipe"
VULKAN_DRIVERS:dm800se = ""
PLATFORMS:dm800se = ""
RPROVIDES:libegl-mesa:append:dm800se = " virtual-egl"
RPROVIDES:libgles2-mesa:append:dm800se = " virtual-libgles2"

# OE-Alliance pastreaza din Mesa numai antetele, asteptand bibliotecile SoC.
# Pe aceasta placa pastram si implementarea software construita de Mesa.
python () {
    if d.getVar('MACHINE') == 'dm800se' and 'class-target' in (d.getVar('OVERRIDES') or '').split(':'):
        d.setVar('PROVIDES', (d.getVar('PROVIDES') or '') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_dm800se_mesa_install')
}

hds_dm800se_mesa_install[dirs] = "${B}"
hds_dm800se_mesa_install() {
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
    test -e ${D}${libdir}/libEGL.so || bbfatal "DM800SE: biblioteca EGL software lipseste"
    test -e ${D}${libdir}/libGLESv2.so || bbfatal "DM800SE: biblioteca GLES software lipseste"
}
