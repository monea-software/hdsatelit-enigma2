# Zgemma H11.S and H11.2H (V14 13.11.2026, brought to 0.8.3 by MDL2412A 24.12.2026; machine h11, Hi3798MV310): without the commercial NTFS
# module, as on H8.2H Plus and the H9 family (airdigital-tntfs-3716mv430.bbappend, -3798mv200.bbappend). The machine asks for the package
# (airdigital-hisil-3798mv310.inc: airdigital-tntfs-${HICHIPSET}); its archive, 3798mv310-tntfs-4.4.176-20200528.zip, holds only tntfs.ko
# (license=Commercial, Tuxera), which may not be distributed. The package stays, empty; NTFS disks go through ntfs-3g.
PR:append = ".hds1"

ALLOW_EMPTY:${PN} = "1"

RDEPENDS:${PN} += "ntfs-3g"

do_install:append() {
	[ -f "${D}/lib/modules/${KV}/extra/tntfs.ko" ] || bbfatal "tntfs.ko nu mai e unde il stim in ${PN}; de citit din nou"
	[ -f "${D}${sysconfdir}/modules-load.d/tntfs.conf" ] || bbfatal "tntfs.conf nu mai e unde il stim in ${PN}; de citit din nou"
	rm -f "${D}/lib/modules/${KV}/extra/tntfs.ko" "${D}${sysconfdir}/modules-load.d/tntfs.conf"
	find "${D}" -mindepth 1 -depth -type d -empty -delete
	rest=$(find "${D}" -mindepth 1 ! -type d)
	[ -z "$rest" ] || bbfatal "in pachetul ${PN} a ramas: $rest"
}
