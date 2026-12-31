# DMC0812A (08.12.2026): copia retetei DM800SE V1 (recipes-dm800se/mesa, cu reparatia MOD0512A ce050048c1) pentru DM800HD
# (BCM7401, fara GPU si fara EGL/GLES al producatorului; libvc5dream n-are arhiva mips32el-nf). Ca pe DM500HD, DM800SE,
# DM800SE V2 si Vu+ Zero: navigatorul (WebKit, randare pe procesor) primeste API-urile de la Mesa softpipe. Fara furnizor,
# proba bitbake -e a cazut pe 08.12 10:30: Nothing RPROVIDES virtual-egl / virtual-libgles2 (wpewebkit, prin hds-navigator).
# Totul sub :dm800 sau sub conditia pe MACHINE.
# Placa nu are un furnizor EGL/GLES proprietar. WebKit pastreaza randarea CPU,
# iar Mesa ofera API-urile de construire si aliasurile de pachet cerute.
PACKAGE_ARCH:class-target:dm800 = "${MACHINE_ARCH}"
PR:append:class-target:dm800 = ".dmc1"
ANY_OF_DISTRO_FEATURES:dm800 = ""
PACKAGECONFIG:class-target:dm800 = "opengl egl gles gallium zlib"
GALLIUMDRIVERS:dm800 = "softpipe"
VULKAN_DRIVERS:dm800 = ""
PLATFORMS:dm800 = ""
RPROVIDES:libegl-mesa:append:dm800 = " virtual-egl"
RPROVIDES:libgles2-mesa:append:dm800 = " virtual-libgles2"

# OE-Alliance pastreaza din Mesa numai antetele, asteptand bibliotecile SoC.
# Pe aceasta placa pastram si implementarea software construita de Mesa.
python () {
    if d.getVar('MACHINE') == 'dm800' and 'class-target' in (d.getVar('OVERRIDES') or '').split(':'):
        d.setVar('PROVIDES', (d.getVar('PROVIDES') or '') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_dm800_mesa_install')
}

hds_dm800_mesa_install[dirs] = "${B}"
hds_dm800_mesa_install() {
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
    test -e ${D}${libdir}/libEGL.so || bbfatal "DM800: biblioteca EGL software lipseste"
    test -e ${D}${libdir}/libGLESv2.so || bbfatal "DM800: biblioteca GLES software lipseste"
}
