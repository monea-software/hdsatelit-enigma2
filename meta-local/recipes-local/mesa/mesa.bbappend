# The H8 HiFB display has no DRM device. Mesa renders into EGL pbuffers.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:class-target:h8 = " file://hds-egl-gl-entrypoints.patch file://hds-gallivm-vfp-d16.patch"
PACKAGE_ARCH:class-target:h8 = "${MACHINE_ARCH}"
PR:append:class-target:h8 = ".kod3"
PACKAGECONFIG:class-target:h8 = "opengl egl gles gallium gallium-llvm glvnd zlib"
ANY_OF_DISTRO_FEATURES:h8 = ""
GALLIUMDRIVERS:h8 = "softpipe,llvmpipe"
VULKAN_DRIVERS:h8 = ""
PLATFORMS:h8 = ""

# Load this ICD only inside Media Center. Other applications retain their
# existing CPU presentation path when the software renderer is installed.
do_install:append:class-target:h8() {
    vendor=${D}${datadir}/glvnd/egl_vendor.d/50_mesa.json
    test -f $vendor || bbfatal "Mesa EGL vendor manifest missing"
    install -d ${D}${libdir}/kodi/egl_vendor.d
    install -m 0644 $vendor ${D}${libdir}/kodi/egl_vendor.d/50_mesa.json
    rm $vendor
}
FILES:libegl-mesa:append:class-target:h8 = " ${libdir}/kodi/egl_vendor.d"
