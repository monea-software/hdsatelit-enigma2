# NOK1212A: bibliotecile OEM 20261115 din OE-Alliance 68c97949.
# Pachetul se aplica numai pe multibox, multiboxpro si multiboxse.
SRCDATE = "20261115"
SRC_URI[md5sum] = "1e8da6367d94f042cfafb402b65168c8"
SRC_URI[sha256sum] = "0e6041f189cff42cd897d18e3315c932a578b0c779104c00216c4224649352e3"
RPROVIDES:${PN} += "libhi_common.so"
RDEPENDS:${PN}:remove = "libbluray openssl10"
# libssl.so al SDK nou cere explicit libstdc++.so.6.
RDEPENDS:${PN}:append = " libstdc++"
PR:append = ".hds3"

# SDK nou: libavformat cere libssl.so/libcrypto.so, fara .1.0.0.
# Nu aducem inapoi fisierele vechi si nici glibc-ul inclus in arhiva OEM.
# Aceeasi corectie GNU_STACK HDS pentru toate bibliotecile instalate.
do_install:append() {
    test -f ${D}${libdir}/hisilicon/libssl.so || bbfatal "SDK Novaler fara libssl.so"
    test -f ${D}${libdir}/hisilicon/libcrypto.so || bbfatal "SDK Novaler fara libcrypto.so"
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
