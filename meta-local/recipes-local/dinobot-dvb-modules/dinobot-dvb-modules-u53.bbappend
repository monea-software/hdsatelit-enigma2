# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Driverele u53 (Vivant DINOBOT 4K mini, Hi3798CV200) fara modulul NTFS comercial: aceeasi schimbare ca
# dinobot-dvb-modules-u57.bbappend (acolo e explicatia intreaga: tntfs.ko e license=Commercial si nu se poate
# redistribui; discurile NTFS le monteaza ntfs-3g prin FUSE, CONFIG_FUSE_FS=y si in defconfig-ul u53, de aceea pachetul
# cere ntfs-3g), plus peticul 2560x1440 al lui hi_fb.ko.
#
# Arhiva u53-drivers-4.4.35-20200710 (sha256 1d543a6f, citita de CVD1312A pe 13.12.2026, 42 de module cu vermagic
# 4.4.35_hi3798cv2x): are tntfs.ko, scriptul `load` are exact un rand `insmod tntfs.ko` si exact un rand
# `insmod hi_fb.ko` (fara vram0_size), iar hi_fb.ko are o data fiecare doua din cele trei semnaturi cautate de clasa
# OE-Alliance hisi-hifb-wqhd (hifb_set_par si hifb_disp_setdispsize), deci peticul se aplica si pazele de mai jos trec
# la fel ca pe u57. Corpul lui do_install:append e acelasi cu cel din dinobot-dvb-modules-u571.bbappend.
# Constructia se opreste cu eroare, nu trece tacut, daca tntfs.ko nu mai e in arhiva (alta arhiva: de citit din nou
# inainte de a schimba ceva), daca `load` nu are exact un rand `insmod tntfs.ko`, sau daca dupa schimbare mai ramane
# tntfs in dosarul modulelor ori in `load`.
# Memoria video ramane cea din fabrica (load fara vram0_size). Cat ia interfata 2K pe CV200 nu e masurat: unde n-ar
# incapea, enigma2 refuza curat rezolutia si tema ramane pe HD Satelit (R2K, skin.py).
# PR cu ".hds2" (ca la u57 si u571), ca pachetul schimbat sa se vada in manifest si in "opkg list-installed".

PR:append = ".hds2"

RDEPENDS:${PN} += "ntfs-3g"

HISI_HIFB_WQHD_PATCH = "1"

do_install:append() {
	extra="${D}${nonarch_base_libdir}/modules/${KV}/extra"
	[ -f "$extra/tntfs.ko" ] || bbfatal "tntfs.ko nu mai e in arhiva driverelor ${PN}; arhiva s-a schimbat, de citit din nou"
	[ "$(grep -c -x 'insmod tntfs\.ko' "$extra/load")" = "1" ] || bbfatal "load din ${PN} nu are exact un rand 'insmod tntfs.ko'"
	rm -f "$extra/tntfs.ko"
	sed -i -e '/^insmod tntfs\.ko$/d' "$extra/load"
	[ ! -e "$extra/tntfs.ko" ] || bbfatal "tntfs.ko a ramas in pachetul ${PN}"
	! grep -q tntfs "$extra/load" || bbfatal "load din ${PN} pomeneste inca tntfs"
	# R2K: hi_fb.ko peticit de clasa hisi-hifb-wqhd (mai sus); memoria video ramane cea din fabrica (load fara vram0_size)
	ldhds="$(find ${D} -path '*/modules/*/extra/load' | head -1)"
	kohds="$(find ${D} -path '*/modules/*/extra/hi_fb.ko' | head -1)"
	[ -n "$kohds" ] && [ -n "$ldhds" ] || bbfatal "R2K: hi_fb.ko sau load lipsesc din ${PN}"
	sed -i -e 's/^insmod hi_fb\.ko video="hi_fb:vram0_size:${HISI_HIFB_WQHD_VRAM0_SIZE}"$/insmod hi_fb.ko/' "$ldhds"
	[ "$(grep -c -x 'insmod hi_fb\.ko' "$ldhds")" = "1" ] || bbfatal "R2K: load din ${PN} nu are exact un rand 'insmod hi_fb.ko'"
	python3 -c 'import sys; d = open(sys.argv[1], "rb").read(); sys.exit(0 if any(bytes.fromhex(n) in d for n in sys.argv[2:]) else 1)' \
		"$kohds" a03500e30a0c52e3 0a0c52e33e0000ca041091e5a03500e3 a03500e3030058e10a0c5793 \
		|| bbfatal "R2K: hi_fb.ko din ${PN} nu e peticit pentru 2560x1440 (alta arhiva a producatorului: de citit din nou)"
}
