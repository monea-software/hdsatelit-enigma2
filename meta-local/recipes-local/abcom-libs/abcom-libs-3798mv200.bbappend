# AB-COM PULSe 4K si PULSe 4K MINI: SDK-ul producatorului ramane intreg in /usr/lib/hisilicon (FLT0512A, 05.12.2026; regula lui
# Eduard din 05.12 01:09: nicio functie, biblioteca sau codec nu se scoate din imagine decat cand imaginea nu incape).
# QVG0412A pusese aici copia filtrului ZGEMMA H8 (filtreaza-biblioteci-h8.py), care scotea FFmpeg-ul SDK, libbluray.so.1,
# libdash si decodorul Dolby libHA.AUDIO.MULTI.decode.so (AC-3 / E-AC-3), numai ca do_rootfs sa treaca de RDEPENDS libbluray
# (reteta e sarita in hdsatelit.conf). Acum: fisierele arhivei raman toate; abcom-libs.inc (OE-A) sterge libssl.so.1.0.0 si
# libcrypto.so.1.0.0, cerute de libavformat.so.57 (NEEDED), deci le punem inapoi pe cele din arhiva, ca NAC0412A pe Novaler;
# dependinta libbluray se scoate (libbluray.so.1 al SDK-ului e in arhiva), openssl10 ramane ca in reteta, libcurl (libcurl.so.4,
# cerut de libdash si libdashadp) se aduce. PR cu ".hds2" (.hds1 era cu filtrul); ".hds3" (PUB0512C, mai jos) repara stiva lui libcrypto.
PR:append = ".hds3"
RDEPENDS:${PN}:remove = "libbluray"
RDEPENDS:${PN}:append = " libcurl"

do_install:append() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}

# PUB0512C (05.12.2026 seara; ca DLB0512A la Novaler si pub0512c-h9*-strat la Zgemma H9): libcrypto.so.1.0.0 al producatorului (abcom-libs
# 3798mv200 20220307, sha256 b316e8d5..., acelasi fisier ca la Novaler si H9) are PT_GNU_STACK cu X (p_flags 7 = RWE). glibc 2.44 din
# imagine refuza la dlopen o biblioteca ce cere stiva executabila, deci libHA.AUDIO.MULTI nu se incarca si AC-3 / E-AC-3 raman mute.
# Stergem marcajul X (p_flags 7 -> 6, un octet) la instalare, pe orice .so din /usr/lib/hisilicon care il are (azi numai
# libcrypto.so.1.0.0, sha256 38c175da... dupa; acelasi octet probat pe receptorul lui Renard, Novaler, 05.12 11:28).
inherit python3native
hds_stiva_fara_x() {
	${PYTHON} - "$1" <<'PYEOF'
import glob, os, struct, sys
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.so*'))):
    if os.path.islink(f) or not os.path.isfile(f):
        continue
    d = bytearray(open(f, 'rb').read())
    # ELF pe 32 de biti, little endian (ARM)
    if len(d) < 52 or d[0] != 0x7f or d[1:4] != b'ELF' or d[4] != 1 or d[5] != 1:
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
do_install:append() {
    hds_stiva_fara_x ${D}${libdir}/hisilicon
}

# PUB0512C (05.12.2026 seara; acelasi postinst ca pachetul abcom-libs .hds3 din feedul 0.8.0 a20 al lui NOV0512A, dupa AS492):
# dupa instalare, daca decodorul MULTI nu e incarcat si OpenSSL 1.0 nu mai cere stiva executabila, scriptul scrie
# /etc/enigma2/hds-driver-nou.json (boot_id de acum), iar meniul reporneste RECEPTORUL. Acelasi octet cu octet ca in feed.
pkg_postinst:${PN}() {
#!/bin/sh
set -e
# HDS repornire Dolby NOV0512A inceput: decodorul MULTI se incarca numai la pornirea receptorului
if [ -z "$D" ]; then
( set +e
jurnal() { mkdir -p /home/root/logs; echo "$(date '+%Y-%m-%d %H:%M:%S') [repornire Dolby] $*" >> /home/root/logs/hds-actualizari.log; }
M=/usr/lib/hisilicon/libHA.AUDIO.MULTI.decode.so
[ -f "$M" ] || exit 0
if grep -l -F libHA.AUDIO.MULTI.decode.so /proc/[0-9]*/maps > /dev/null 2>&1; then exit 0; fi
command -v python3 > /dev/null 2>&1 || exit 0
python3 - << 'HDS_STIVA_X' || { jurnal "decodorul MULTI nu e incarcat, dar OpenSSL 1.0 din /usr/lib/hisilicon cere inca stiva executabila: fara repornire"; exit 0; }
import struct, sys
def stiva_x(cale):
    try:
        with open(cale, 'rb') as f:
            h = f.read(52)
            if len(h) < 52 or h[:4] != b'\x7fELF' or h[4] != 1 or h[5] != 1:
                return False
            phoff, = struct.unpack_from('<I', h, 28)
            phentsize, phnum = struct.unpack_from('<HH', h, 42)
            f.seek(phoff)
            t = f.read(phentsize * phnum)
        for i in range(phnum):
            if struct.unpack_from('<I', t, i * phentsize)[0] == 0x6474e551:
                return bool(struct.unpack_from('<I', t, i * phentsize + 24)[0] & 1)
        return False
    except (IOError, OSError, struct.error):
        return False
sys.exit(1 if any(stiva_x('/usr/lib/hisilicon/' + n) for n in ('libcrypto.so.1.0.0', 'libssl.so.1.0.0')) else 0)
HDS_STIVA_X
B=$(cat /proc/sys/kernel/random/boot_id 2> /dev/null)
[ -n "$B" ] || exit 0
S=/etc/enigma2/hds-driver-nou.json
mkdir -p /etc/enigma2
if printf '{"boot_id": "%s", "pachete": ["abcom-libs-3798mv200"], "ora": %s}\n' "$B" "$(date +%s)" > "$S.tmp" && mv -f "$S.tmp" "$S"; then
	jurnal "decodorul MULTI nu e incarcat la pornirea de acum: cer repornirea completa a receptorului ($S)"
fi
) || true
fi
# HDS repornire Dolby NOV0512A sfarsit
exit 0
}
