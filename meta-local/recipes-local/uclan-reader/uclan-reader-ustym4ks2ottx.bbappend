# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Uclan Ustym 4K S2 OTT X (ustym4ks2ottx, MDD1912B 19.12.2026): the vendor libreader (archive
# ustym4ks2ottx-libreader-20230217, sha256 8e50d896...) checks the board authorisation before it becomes a daemon, like
# the Ustym 4K PRO one (uclan-reader-ustym4kpro.bbappend has the full explanation). The meta-uclan recipe itself flips the
# same single byte (0a30c5e5 -> 0a20c5e5, do_install:append of uclan-reader-ustym4ks2ottx.bb). Here only a guard, the
# same as for ustym4kpro: md5 of the archive file (measured 19.12.2026) or md5 after the flip, the pattern exactly once.
HDS_LIBREADER_MD5_ARHIVA = "e23f9e00af340950db549e70a6e46a00"
HDS_LIBREADER_MD5_SCHIMBAT = "fb478fddb68f7ab92abb8a23b5bf4a3b"
PR:append = ".hds1"

do_install:append() {
	python3 - "${D}${bindir}/libreader" "${HDS_LIBREADER_MD5_ARHIVA}" "${HDS_LIBREADER_MD5_SCHIMBAT}" <<'PYEOF'
import hashlib
import sys
path, md5_archive, md5_flipped = sys.argv[1:4]
data = open(path, 'rb').read()
if hashlib.md5(data).hexdigest() == md5_flipped:
    # the OE-Alliance 6.0 recipe already did the same flip
    print('libreader: flag byte already flipped by the recipe, md5 %s' % md5_flipped)
    sys.exit(0)
if hashlib.md5(data).hexdigest() != md5_archive:
    sys.exit('libreader: md5 %s, expected %s or %s (another vendor archive)' % (hashlib.md5(data).hexdigest(), md5_archive, md5_flipped))
old, new = bytes.fromhex('0a30c5e5'), bytes.fromhex('0a20c5e5')
if data.count(old) != 1:
    sys.exit('libreader: pattern found %d times, expected once' % data.count(old))
data = data.replace(old, new, 1)
if hashlib.md5(data).hexdigest() != md5_flipped:
    sys.exit('libreader: md5 after the flip %s, expected %s' % (hashlib.md5(data).hexdigest(), md5_flipped))
open(path, 'wb').write(data)
print('libreader: authorisation flag byte flipped, md5 %s' % md5_flipped)
PYEOF
}
