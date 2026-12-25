# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# GigaBlue UHD TRIO 4K PRO (gbtrio4kpro): aceeasi paza ca gigablue-reader-gbtrio4k.bbappend (acolo e explicatia). Arhiva
# gbtrio4kpro-libreader-20230804 (SHA256 97b18ff4 ca in reteta): libreader de 568 368 o, steagul de autorizare cu tiparul
# 0a30c5e5 o data, la 0x2a268, in acelasi sir de instructiuni ca la Trio (0x27e08; numai adresele salturilor difera), deci
# aceeasi schimbare de un octet pe care reteta din OE-Alliance 6.0 o face singura (do_install:append din
# gigablue-reader-gbtrio4kpro.bb). Paze: md5-ul fisierului din arhiva, tiparul exact o data, md5-ul de dupa schimbare
# (GBT0112A, 01.12.2026, citite pe PC din arhiva producatorului, nimic rulat).
HDS_LIBREADER_MD5_ARHIVA = "d96562a30c3fd6d899d572700e646e37"
HDS_LIBREADER_MD5_SCHIMBAT = "ba922b96af4bdb2faea370c680449ff0"
PR:append = ".hds1"

do_install:append() {
	python3 - "${D}${bindir}/libreader" "${HDS_LIBREADER_MD5_ARHIVA}" "${HDS_LIBREADER_MD5_SCHIMBAT}" <<'EOF'
import hashlib
import sys
cale, md5_arhiva, md5_schimbat = sys.argv[1:4]
date = open(cale, 'rb').read()
if hashlib.md5(date).hexdigest() == md5_schimbat:
    # reteta din OE-Alliance 6.0 face ea insasi aceeasi schimbare (do_install:append din gigablue-reader-gbtrio4kpro.bb)
    print('libreader: octetul steagului e deja schimbat de reteta, md5 %s' % md5_schimbat)
    sys.exit(0)
if hashlib.md5(date).hexdigest() != md5_arhiva:
    sys.exit('libreader: md5 %s, astept %s sau %s (alta arhiva a producatorului)' % (hashlib.md5(date).hexdigest(), md5_arhiva, md5_schimbat))
vechi, nou = bytes.fromhex('0a30c5e5'), bytes.fromhex('0a20c5e5')
if date.count(vechi) != 1:
    sys.exit('libreader: tiparul apare de %d ori, astept o data' % date.count(vechi))
date = date.replace(vechi, nou, 1)
if hashlib.md5(date).hexdigest() != md5_schimbat:
    sys.exit('libreader: dupa schimbare md5 %s, astept %s' % (hashlib.md5(date).hexdigest(), md5_schimbat))
open(cale, 'wb').write(date)
print('libreader: octetul steagului de autorizare schimbat, md5 %s' % md5_schimbat)
EOF
}
