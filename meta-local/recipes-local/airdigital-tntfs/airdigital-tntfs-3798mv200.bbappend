# TNTFS OEM ramane pe 4.4.35. Pachet gol, NTFS prin ntfs-3g.
PR:append = ".hds2"

ALLOW_EMPTY:${PN} = "1"

RDEPENDS:${PN} += "ntfs-3g"

do_install:append() {
	[ -f "${D}/lib/modules/${KV}/extra/tntfs.ko" ] || bbfatal "tntfs.ko nu mai e unde il stim in ${PN}; de citit din nou"
	[ -f "${D}${sysconfdir}/modules-load.d/tntfs.conf" ] || bbfatal "tntfs.conf nu mai e unde il stim in ${PN}; de citit din nou"
	# KV al acestei retete poate ramane vechi dupa schimbarea nucleului masinii.
	# Curatam si cealalta destinatie cunoscuta, apoi refuzam orice alt rest.
	for kv in "${KV}" 4.4.35 4.4.176; do
		rm -f "${D}/lib/modules/$kv/extra/tntfs.ko"
	done
	rm -f "${D}${sysconfdir}/modules-load.d/tntfs.conf"
	find "${D}" -mindepth 1 -depth -type d -empty -delete
	rest=$(find "${D}" -mindepth 1 ! -type d)
	[ -z "$rest" ] || bbfatal "in pachetul ${PN} a ramas: $rest"
}
