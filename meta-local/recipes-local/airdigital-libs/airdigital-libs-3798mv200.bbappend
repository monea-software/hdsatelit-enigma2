# ZGEMMA H8.2H SE (masina h8se): SDK-ul producatorului ramane intreg in /usr/lib/hisilicon (FLT0512A, 05.12.2026; regula lui
# Eduard din 05.12 01:09: nicio functie, biblioteca sau codec nu se scoate din imagine decat cand imaginea nu incape).
# Pana acum filtreaza-biblioteci-h8.py (ZG1, 20.11) scotea FFmpeg-ul SDK, libbluray.so.1, libdash si decodorul Dolby
# libHA.AUDIO.MULTI.decode.so (AC-3 / E-AC-3, acelasi fisier ca pe Novaler), fara lipsa de loc (UBI 243,75 MiB din 400 MiB).
# airdigital-libs.inc (OE-A) sterge libssl.so.1.0.0 si libcrypto.so.1.0.0, cerute de libavformat.so.57 (NEEDED), deci MULTI nu
# s-ar incarca: le punem inapoi pe cele din arhiva, ca NAC0412A pe Novaler. libbluray: dependinta se scoate (reteta e sarita in
# hdsatelit.conf; libbluray.so.1 al SDK-ului e in arhiva); openssl10 ramane ca in reteta; libcurl (libcurl.so.4, cerut de libdash
# si libdashadp) se aduce. PR cu ".hds2": .hds1 (cu filtrul) e publicat; pachetul nou ajunge si prin actualizare.
PR:append:h8se = ".hds2"
RDEPENDS:${PN}:remove:h8se = "libbluray"
RDEPENDS:${PN}:append:h8se = " libcurl"

do_install:append:h8se() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}

# Zgemma H9.2H SE / H9S SE, H9 COMBO / H9 TWIN, H9 TWIN SE (ZGA0412A, 04.12.2026): airdigital-libs.inc cere RDEPENDS libbluray
# si openssl10. libbluray nu intra in imaginea HD Satelit (SKIP_RECIPE din hdsatelit.conf, PACKAGE_EXCLUDE din strat-60), deci
# do_rootfs ar cadea ("requires libbluray"), ca la Novaler (MBX0412A). Dependinta se scoate; fisierele OEM raman exact cele din
# catalogul vendor (pe H9 fara filtrul H8). PR neschimbat. Aceleasi trei randuri pe toate ramurile zga-h9*-strat.
RDEPENDS:${PN}:remove:h9se = "libbluray"
RDEPENDS:${PN}:remove:h9combo = "libbluray"
RDEPENDS:${PN}:remove:h9combose = "libbluray"

# FLT0512A (05.12.2026; Eduard 05.12 01:09: nicio functie, biblioteca sau codec nu se scoate din imagine decat cand nu incape):
# pe H9 decodorul Dolby al placii, libHA.AUDIO.MULTI.decode.so (AC-3 / E-AC-3, prin libavcodec.so.57 al SDK-ului), nu s-ar
# incarca, fiindca libavformat.so.57 cere libssl.so.1.0.0 si libcrypto.so.1.0.0 (NEEDED), iar airdigital-libs.inc le sterge
# (aceeasi cauza ca pe Novaler, NAC0412A). Le punem inapoi pe cele din arhiva, in /usr/lib/hisilicon; libcurl (libcurl.so.4,
# cerut de libdash si libdashadp ale SDK-ului) se aduce. Inchiderea NEEDED a arhivei 20200625 e completa dupa asta
# (R/FLT0512A/inchidere_sdk.py). PR cu ".hds1" a pus fisierele; ".hds2" (PUB0512C, mai jos) repara stiva lui libcrypto:
# pachetul schimbat se vede in manifest si ajunge prin actualizare (opkg upgrade) pe receptoarele H9 cu 0.8.0.
PR:append:h9se = ".hds2"
PR:append:h9combo = ".hds2"
PR:append:h9combose = ".hds2"
RDEPENDS:${PN}:append:h9se = " libcurl"
RDEPENDS:${PN}:append:h9combo = " libcurl"
RDEPENDS:${PN}:append:h9combose = " libcurl"
do_install:append:h9se() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}
do_install:append:h9combo() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}
do_install:append:h9combose() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}

# PUB0512C (05.12.2026 seara; ca DLB0512A la Novaler, AS469): libcrypto.so.1.0.0 al producatorului (zgemma-libs-3798mv200-20200625,
# sha256 b316e8d5..., acelasi fisier ca la Novaler) are PT_GNU_STACK cu X (p_flags 7 = RWE). glibc 2.44 din imagine refuza la
# dlopen o biblioteca ce cere stiva executabila, deci libHA.AUDIO.MULTI nu se incarca si AC-3 / E-AC-3 raman mute. Stergem marcajul
# X (p_flags 7 -> 6, un octet) la instalare, pe orice .so din /usr/lib/hisilicon care il are (azi numai libcrypto.so.1.0.0, sha256
# 38c175da... dupa; acelasi octet probat pe receptorul lui Renard, Novaler, 05.12 11:28: MULTI se incarca, AC3 se aude).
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
do_install:append:h9se() {
    hds_stiva_fara_x ${D}${libdir}/hisilicon
}
do_install:append:h9combo() {
    hds_stiva_fara_x ${D}${libdir}/hisilicon
}
do_install:append:h9combose() {
    hds_stiva_fara_x ${D}${libdir}/hisilicon
}

# PUB0512C (05.12.2026 seara; acelasi postinst ca pachetul airdigital-libs .hds2 din feedul 0.8.0 a20 al lui NOV0512A, dupa AS492):
# decodorul MULTI se incarca in procesul driverului numai la pornirea receptorului, deci dupa instalare, daca decodorul nu e
# incarcat si OpenSSL 1.0 nu mai cere stiva executabila, scriptul scrie /etc/enigma2/hds-driver-nou.json (boot_id de acum), iar
# meniul reporneste RECEPTORUL. Scriptul e acelasi octet cu octet cu cel din feed; il pun numai pe h9se, h9combo, h9combose.
hds_postinst_dolby() {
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
if printf '{"boot_id": "%s", "pachete": ["airdigital-libs-3798mv200"], "ora": %s}\n' "$B" "$(date +%s)" > "$S.tmp" && mv -f "$S.tmp" "$S"; then
	jurnal "decodorul MULTI nu e incarcat la pornirea de acum: cer repornirea completa a receptorului ($S)"
fi
) || true
fi
# HDS repornire Dolby NOV0512A sfarsit
exit 0
}
python () {
    if d.getVar('MACHINE') in ('h9se', 'h9combo', 'h9combose', 'h8se'):
        d.setVar('pkg_postinst:%s' % d.getVar('PN'), d.getVar('hds_postinst_dolby', False))
}

# DSN1012A (10.12.2026; Eduard 13:01: "problema cu sunetul sa o pui in feed pentru toate receptoarele care nu au sunetul facut cum
# trebuie"): ZGEMMA H8.2H SE (h8se) primea pana acum numai OpenSSL 1.0 inapoi (FLT0512A), dar libcrypto.so.1.0.0 al arhivei
# zgemma-libs-3798mv200-20260402 (sha256 742a70ab...) are si el PT_GNU_STACK cu X (p_flags 7), ca arhiva H9: glibc 2.44 refuza
# dlopen-ul, deci MULTI n-ar fi sunat nici cu .hds2. Aceeasi reparatie ca pe H9: bitul X sters la do_install si postinst-ul de
# repornire (masina h8se adaugata in python () de mai sus; scriptul e acelasi octet cu octet, pachetul are acelasi nume).
do_install:append:h8se() {
    hds_stiva_fara_x ${D}${libdir}/hisilicon
}
# Pachetul H8 SE (arhiva 20260402) are acelasi nume si aceeasi arhitectura cortexa15hf-neon-vfpv4 ca pachetul H9 (arhiva 20200625),
# iar versiunea lui e mai mare: in feedul comun, toate receptoarele H9 l-ar fi luat (risc scris de FLT0512A). Pe h8se pachetul
# merge in arhitectura masinii (dosarul h8se al feedului), pe care numai H8 SE o citeste; H9 ramane neschimbat.
PACKAGE_ARCH:h8se = "${MACHINE_ARCH}"
