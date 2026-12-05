# Novaler Multibox 4K SE, PRO si 4K (meta-maxytec, MBX0412A 04.12.2026): maxytec-libs.inc cere RDEPENDS libbluray si
# openssl10. libbluray nu intra in imaginea HD Satelit (SKIP_RECIPE si politica discurilor din hdsatelit.conf; FFmpeg-ul
# nostru nu il foloseste), deci do_rootfs cadea: "maxytec-libs-3798mv200 requires libbluray". Ca la ZGEMMA H8 SE
# (airdigital-libs-3798mv200.bbappend), dependinta se scoate. libbluray.so.1 al SDK ramane in /usr/lib/hisilicon (fisier OEM).
RDEPENDS:${PN}:remove = "libbluray"

# NAC0412A (05.12.2026): canalele DVB cu sunet AC-3 / E-AC-3 erau mute (forum 681 #5980, asistenta AS448), si pe downmix si
# pe trecerea directa. Decodorul Dolby al placii e libHA.AUDIO.MULTI.decode.so ("hisil decoder": AC-3 / E-AC-3 prin
# libavcodec.so.57 al SDK; tot el deschide AC3PASSTHROUGH). MULTI cere libavformat.so.57, iar acesta libssl.so.1.0.0 si
# libcrypto.so.1.0.0 (NEEDED). maxytec-libs.inc le sterge din /usr/lib/hisilicon ("OpenSSL este al sistemului") si cere
# RDEPENDS openssl10, dar pachetul openssl10 are numai /etc/ssl si /usr/lib/ssl: bibliotecile sunt in libssl10/libcrypto10,
# pe care nu le cere nimeni. Fara ele procesul driverului (/dev/exe) nu poate incarca MULTI (pe receptor: in maps lipsesc
# MULTI, libavcodec.so.57 si AC3PASSTHROUGH). Le punem inapoi pe cele doua din arhiva producatorului, in acelasi loc in care
# le pune ea (/usr/lib/hisilicon, cautat de procesul driverului inaintea lui /usr/lib), deci numai SDK-ul le vede.
# PR cu ".hds1": pachetul schimbat se vede in manifest si ajunge prin feed (opkg upgrade) pe receptoarele cu 0.8.0.
PR:append = ".hds1"

do_install:append() {
	install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}
