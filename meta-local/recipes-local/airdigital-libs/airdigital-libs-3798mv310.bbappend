# Zgemma H11.S and H11.2H (MDL2412A, 24.12.2026; machine h11, Hi3798MV310): the SDK of the manufacturer stays whole in /usr/lib/hisilicon, as on
# H8.2H Plus (airdigital-libs-3716mv430.bbappend), whose archive has the same shape. Read in zgemma-libs-3798mv310-20210324.zip (sha256 4540dace...):
# - libssl.so, libcrypto.so and libbluray.so.1 are inside, without the 1.0.0 suffix, so the rm of the OE-Alliance recipe does not touch them and
#   libavformat.so.57, asked by the Dolby decoder libHA.AUDIO.MULTI.decode.so, finds all it needs in the same folder;
# - no library asks for an executable stack (PT_GNU_STACK without X on every one), so glibc 2.44 loads them as they are, unlike the old MV200 SDK;
# - libcurl.so.4 (libdash, libdashadp, libdrmlicense) and libstdc++ are the only libraries it takes from the system.
# So the dependency on libbluray goes away and libcurl comes in. openssl10 stays as in the recipe, as on H8.2H Plus.
PR:append = ".hds1"
RDEPENDS:${PN}:remove = "libbluray"
RDEPENDS:${PN}:append = " libcurl libstdc++"

do_install:append() {
	for f in libssl.so libcrypto.so libbluray.so.1 libavformat.so.57 libHA.AUDIO.MULTI.decode.so; do
		[ -f "${D}${libdir}/hisilicon/$f" ] || bbfatal "SDK MV310: $f is missing from /usr/lib/hisilicon; read the archive again"
	done
}
