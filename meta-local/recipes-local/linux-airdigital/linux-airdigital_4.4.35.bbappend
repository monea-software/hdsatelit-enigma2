FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:h8se = " file://0001-romblock-refuse-negative-mapped-offset.patch"

inherit hds-xbox-kernel

require hds-zram-h8.inc
