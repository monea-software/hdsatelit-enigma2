# Hi3716MV430 exposes the Linux-DVB decoder used by the image player.
# Its older AVPLAY allocation ABI rejects the generic default video channel.
HISI_LINUX_DVB_MACHINES:append:h8 = " h8"
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:h8 = " file://hds-hisi-fhd.patch file://hds-hisi-drain-tail.patch"
CFLAGS:append:h8 = " -DHDS_HISI_FHD=1"
PR:append:h8 = ".kod5"
