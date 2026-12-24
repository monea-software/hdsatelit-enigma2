# Zero has no SoC EGL/GLES provider. WPE needs Mesa at build time and
# the corresponding runtime packages on USB and in the NAND add-on feed.
PACKAGE_ARCH:class-target:vuzero = "${MACHINE_ARCH}"
PR:append:class-target:vuzero = ".vze1"
ANY_OF_DISTRO_FEATURES:vuzero = ""
PACKAGECONFIG:class-target:vuzero = "opengl egl gles gallium zlib"
GALLIUMDRIVERS:vuzero = "softpipe"
VULKAN_DRIVERS:vuzero = ""
PLATFORMS:vuzero = ""
RPROVIDES:libegl-mesa:append:vuzero = " virtual-egl"
RPROVIDES:libgles2-mesa:append:vuzero = " virtual-libgles2"

python () {
    if d.getVar('MACHINE') == 'vuzero' and 'class-target' in d.getVar('OVERRIDES').split(':'):
        d.setVar('PROVIDES', d.getVar('PROVIDES') + ' virtual/egl virtual/libgles2')
        d.appendVarFlag('do_install', 'postfuncs', ' hds_vuzero_mesa_install')
}

# Restore only the libraries removed by the OE-Alliance install step.
# Keep the headers already adjusted for the target by OE-Core.
hds_vuzero_mesa_install[dirs] = "${B}"
hds_vuzero_mesa_install() {
    cd "${B}"
    stage="${WORKDIR}/hds-zero-mesa"
    rm -rf "$stage"
    meson install --destdir "$stage" --no-rebuild
    for lib in EGL GLESv1_CM GLESv2 gbm; do
        for file in "$stage${libdir}/lib$lib.so"*; do
            [ -e "$file" ] || [ -L "$file" ] || continue
            cp -P "$file" "${D}${libdir}/"
        done
    done
    rm -rf "$stage"
    test -e "${D}${libdir}/libEGL.so" || bbfatal "Vu+ Zero: missing software EGL library"
    test -e "${D}${libdir}/libGLESv2.so" || bbfatal "Vu+ Zero: missing software GLES library"
}
