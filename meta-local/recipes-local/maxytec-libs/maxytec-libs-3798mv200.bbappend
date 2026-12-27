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
# PR cu ".hds2" (".hds1" a pus fisierele; .hds2 repara stiva): pachetul schimbat se vede in manifest si ajunge prin feed (opkg upgrade) pe receptoarele cu 0.8.0.
PR:append = ".hds2"

do_install:append() {
	install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}

# DLB0512A (05.12.2026, AS469): libcrypto.so.1.0.0 al producatorului are PT_GNU_STACK cu X (p_flags 7 = RWE); glibc 2.44 din
# imagine refuza la dlopen o biblioteca ce cere stiva executabila ("cannot enable executable stack as shared object requires"),
# deci libHA.AUDIO.MULTI nu se incarca si AC-3 ramane mut. Stergem marcajul X (p_flags 7 -> 6, un octet) la instalare, pe orice
# .so din /usr/lib/hisilicon care il are (azi numai libcrypto.so.1.0.0, sha256 38c175da... dupa).
do_install:append() {
	python3 - ${D}${libdir}/hisilicon <<'PYEOF'
import glob, os, struct, sys
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.so*'))):
    if os.path.islink(f):
        continue
    d = bytearray(open(f, 'rb').read())
    if d[:4] != b'ELF' or d[4] != 1 or d[5] != 1:
        continue
    phoff, = struct.unpack_from('<I', d, 28)
    es, n = struct.unpack_from('<HH', d, 42)
    for i in range(n):
        o = phoff + i * es
        if struct.unpack_from('<I', d, o)[0] == 0x6474e551:
            v, = struct.unpack_from('<I', d, o + 24)
            if v & 1:
                struct.pack_into('<I', d, o + 24, v & ~1)
                open(f, 'wb').write(d)
                print('GNU_STACK fara X: %s' % f)
PYEOF
}
