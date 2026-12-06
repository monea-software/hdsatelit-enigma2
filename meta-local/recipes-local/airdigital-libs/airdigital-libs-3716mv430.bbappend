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
