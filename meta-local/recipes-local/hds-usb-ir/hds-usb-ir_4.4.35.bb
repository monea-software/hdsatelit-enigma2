SUMMARY = "USB infrared receivers (SoundGraph iMON, Microsoft MCE) for a kernel built without them"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# Hitube 4K (u55): its defconfig has MEDIA_RC_SUPPORT off, so files/bluetooth/usb-hid.cfg cannot turn on IR_IMON and IR_MCEUSB as on u57.
# Here rc-core and the two drivers are built from the very source of that kernel as modules beside it: the kernel in the image that is already
# checked stays byte for byte the same, and only somebody who has such a receiver installs them from the feed.
COMPATIBLE_MACHINE = "^u55$"
inherit module

SRC_URI = "file://Makefile"
S = "${UNPACKDIR}"
B = "${WORKDIR}/build"
do_configure[depends] += "virtual/kernel:do_shared_workdir"
do_configure() {
    rm -rf ${B}/* && cp -r ${STAGING_KERNEL_DIR}/drivers/media/rc/. ${B}/
    install -m 0644 ${UNPACKDIR}/Makefile ${B}/Makefile
    rm -f ${B}/keymaps/Makefile
}
