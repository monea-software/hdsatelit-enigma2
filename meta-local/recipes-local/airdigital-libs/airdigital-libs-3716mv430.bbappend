# ZGEMMA H8.2H Plus (masina h8): SDK-ul producatorului ramane intreg in /usr/lib/hisilicon (FLT0512A, 05.12.2026; regula lui
# Eduard din 05.12 01:09: nicio functie, biblioteca sau codec nu se scoate din imagine decat cand imaginea nu incape).
# Pana acum filtreaza-biblioteci-h8.py (ZG1, 20.11) scotea FFmpeg-ul SDK (libavcodec.so.57 ...), OpenSSL-ul lui, libbluray.so.1,
# libdash si tot ce depindea de ele, intre care decodorul Dolby libHA.AUDIO.MULTI.decode.so (AC-3 / E-AC-3), numai ca sa treaca
# do_rootfs de RDEPENDS libbluray (reteta libbluray e sarita in hdsatelit.conf). Loc era: UBI 237,75 MiB din limita de 360 MiB.
# Acum: fisierele arhivei raman toate (libssl.so si libcrypto.so ale arhivei Plus n-au sufix, deci rm-ul OE-A nu le atinge),
# dependinta libbluray se scoate (libbluray.so.1 al SDK-ului e in arhiva), openssl10 ramane ca in reteta OE-A, iar libcurl
# (libcurl.so.4, cerut de libdash, libdashadp si libdrmlicense ale SDK-ului) se aduce, ca toate bibliotecile sa se poata incarca.
# PR cu ".hds2": .hds1 (cu filtrul) e publicat; pachetul nou ajunge si prin actualizare.
PR:append:h8 = ".hds2"
RDEPENDS:${PN}:remove:h8 = "libbluray"
RDEPENDS:${PN}:append:h8 = " libcurl"

# DSN1012A (10.12.2026; Eduard 13:01: "problema cu sunetul sa o pui in feed pentru toate receptoarele care nu au sunetul facut
# cum trebuie"): pe receptor decodorul MULTI se incarca in procesul driverului numai la pornirea receptorului (proba pe .132:
# fisierele puse, apoi repornirea, si abia atunci Sky Cinema Action are sunet). Deci dupa instalarea din feed, daca MULTI nu e
# incarcat, scriptul scrie /etc/enigma2/hds-driver-nou.json (boot_id de acum), iar meniul (Components/HdsActualizari) cere
# repornirea RECEPTORULUI, ca la H9 si Novaler. Aceeasi forma ca hds_postinst_dolby din airdigital-libs-3798mv200.bbappend,
# cu numele pachetului H8 si cu OpenSSL-ul arhivei Plus (libssl.so / libcrypto.so fara sufix, stiva lor e deja fara X).
hds_postinst_dolby_h8() {
#!/bin/sh
set -e
# HDS repornire Dolby DSN1012A inceput: decodorul MULTI se incarca numai la pornirea receptorului
if [ -z "$D" ]; then
( set +e
jurnal() { mkdir -p /home/root/logs; echo "$(date '+%Y-%m-%d %H:%M:%S') [repornire Dolby] $*" >> /home/root/logs/hds-actualizari.log; }
M=/usr/lib/hisilicon/libHA.AUDIO.MULTI.decode.so
[ -f "$M" ] || exit 0
if grep -l -F libHA.AUDIO.MULTI.decode.so /proc/[0-9]*/maps > /dev/null 2>&1; then exit 0; fi
command -v python3 > /dev/null 2>&1 || exit 0
python3 - << 'HDS_STIVA_X' || { jurnal "decodorul MULTI nu e incarcat, dar OpenSSL din /usr/lib/hisilicon cere inca stiva executabila: fara repornire"; exit 0; }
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
sys.exit(1 if any(stiva_x('/usr/lib/hisilicon/' + n) for n in ('libcrypto.so', 'libssl.so')) else 0)
HDS_STIVA_X
B=$(cat /proc/sys/kernel/random/boot_id 2> /dev/null)
[ -n "$B" ] || exit 0
S=/etc/enigma2/hds-driver-nou.json
mkdir -p /etc/enigma2
if printf '{"boot_id": "%s", "pachete": ["airdigital-libs-3716mv430"], "ora": %s}\n' "$B" "$(date +%s)" > "$S.tmp" && mv -f "$S.tmp" "$S"; then
	jurnal "decodorul MULTI nu e incarcat la pornirea de acum: cer repornirea completa a receptorului ($S)"
fi
) || true
fi
# HDS repornire Dolby DSN1012A sfarsit
exit 0
}
python () {
    if d.getVar('MACHINE') == 'h8':
        d.setVar('pkg_postinst:%s' % d.getVar('PN'), d.getVar('hds_postinst_dolby_h8', False))
}
