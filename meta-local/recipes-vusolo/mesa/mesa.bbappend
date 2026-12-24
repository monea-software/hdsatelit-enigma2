# VSO0512A (05.12.2026): copia retetei DSE0512A/DHD0412A pentru Vu+ Solo (BCM7325, fara EGL/GLES proprietar: vusolo.conf n-are
# vuplus-libgles). Pe varianta A (usb) navigatorul intra in imagine (nu e hdsflashmic), deci WebKit cere EGL/GLES la rulare.
# Totul sub :vusolo sau sub conditia pe MACHINE.
# Placa nu are un furnizor EGL/GLES proprietar. WebKit pastreaza randarea CPU,
# iar Mesa ofera API-urile de construire si aliasurile de pachet cerute.
PACKAGE_ARCH:class-target:vusolo = "${MACHINE_ARCH}"
PR:append:class-target:vusolo = ".vso1"
ANY_OF_DISTRO_FEATURES:vusolo = ""
PACKAGECONFIG:class-target:vusolo = "opengl egl gles gallium zlib"
GALLIUMDRIVERS:vusolo = "softpipe"
VULKAN_DRIVERS:vusolo = ""
PLATFORMS:vusolo = ""
RPROVIDES:libegl-mesa:append:vusolo = " virtual-egl"
RPROVIDES:libgles2-mesa:append:vusolo = " virtual-libgles2"

# OE-Alliance pastreaza din Mesa numai antetele, asteptand bibliotecile SoC.
# Pe aceasta placa pastram si implementarea software construita de Mesa.
python () {
    if d.getVar('MACHINE') == 'vusolo' and 'class-target' in (d.getVar('OVERRIDES') or '').split(':'):
        d.setVar('PROVIDES', (d.getVar('PROVIDES') or '') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_vusolo_mesa_install')
}

hds_vusolo_mesa_install[dirs] = "${B}"
hds_vusolo_mesa_install() {
    # CZT0712A (07.12.2026): vusolo-stick a cazut aici (07.12 01:15, "Install data not found. Run this command in build
    # directory root."): postfunctia nu primeste dirs-ul sarcinii, iar meson install cere directorul de constructie. Ca la
    # DM500HD/DM800SE (MOD0512A ce050048c1): din ${B}, intr-un dosar separat, si in ${D} numai bibliotecile sterse de
    # bbappend-ul OE-Alliance, ca sa ramana ce au facut do_install:append-urile (eglplatform.h peticit de OE-core fara X11)
    cd ${B}
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    meson install --destdir ${WORKDIR}/hds-mesa-biblioteci --no-rebuild
    for b in ${WORKDIR}/hds-mesa-biblioteci${libdir}/libEGL.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv1_CM.so* \
             ${WORKDIR}/hds-mesa-biblioteci${libdir}/libGLESv2.so* ${WORKDIR}/hds-mesa-biblioteci${libdir}/libgbm.so*; do
        [ -e "$b" ] || [ -L "$b" ] || continue
        cp -P "$b" ${D}${libdir}/
    done
    rm -rf ${WORKDIR}/hds-mesa-biblioteci
    test -e ${D}${libdir}/libEGL.so || bbfatal "Vu+ Solo: biblioteca EGL software lipseste"
    test -e ${D}${libdir}/libGLESv2.so || bbfatal "Vu+ Solo: biblioteca GLES software lipseste"
}
