# OE-Alliance 6.0, BSP MV200 din 29.11.2026.
SRCDATE = "20261115"
SRC_URI[md5sum] = "1e8da6367d94f042cfafb402b65168c8"
SRC_URI[sha256sum] = "0e6041f189cff42cd897d18e3315c932a578b0c779104c00216c4224649352e3"

inherit python3native
RPROVIDES:${PN} += "libhi_common.so"
RDEPENDS:${PN}:remove = "libbluray openssl10"
RDEPENDS:${PN}:append = " libcurl libstdc++"
PR:append = ".hds4"

do_install:append() {
    test -f ${D}${libdir}/hisilicon/libssl.so || bbfatal "SDK MV200 fara libssl.so"
    test -f ${D}${libdir}/hisilicon/libcrypto.so || bbfatal "SDK MV200 fara libcrypto.so"
	${PYTHON} - ${D}${libdir}/hisilicon <<'PYEOF'
import glob, os, struct, sys
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.so*'))):
    if os.path.islink(f):
        continue
    d = bytearray(open(f, 'rb').read())
    if d[:4] != b'\x7fELF' or d[4] != 1 or d[5] != 1:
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
