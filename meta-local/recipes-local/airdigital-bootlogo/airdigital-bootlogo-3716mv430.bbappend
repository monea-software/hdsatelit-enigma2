FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:h8 = " file://logo-hdsatelit.img"
PR:append:h8 = ".hds1"

do_deploy:append:h8() {
    install -m 0644 ${UNPACKDIR}/logo-hdsatelit.img ${DEPLOY_DIR_IMAGE}/zgemma-partitions-${MACHINE}/${MACHINE}/logo.img
}
