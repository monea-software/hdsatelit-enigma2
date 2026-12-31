# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Driverele GigaBlue UHD TRIO 4K PRO (masina gbmv200, MACHINEBUILD gbtrio4kpro, arhiva gbtrio4kpro-hiko-20240301, SHA256
# d03e7415 ca in reteta): numai interfata 2560x1440 (R2K), acelasi corp ca gigablue-dvb-modules-gbtrio4k.bbappend (acolo e
# explicatia). hi_fb.ko din arhiva e acelasi fisier ca la Trio si SF8008 (md5 217694ef), iar `load` e cel Trio cu patru
# randuri in plus (oled.ko pentru afisajul din fata, uwe5621_bsp_sdio.ko, uwe5621_wifi.ko si sprdbt_tty.ko pentru
# Wi-Fi/Bluetooth intern); randul `insmod hi_fb.ko` e acelasi, deci aceleasi paze (GBT0112A, 01.12.2026).
HISI_HIFB_WQHD_PATCH = "1"
PR:append = ".hds1"

do_install:append() {
	# R2K: hi_fb.ko peticit de clasa hisi-hifb-wqhd; memoria video ramane cea din fabrica (load fara vram0_size)
	ldhds="$(find ${D} -path '*/modules/*/extra/load' | head -1)"
	kohds="$(find ${D} -path '*/modules/*/extra/hi_fb.ko' | head -1)"
	[ -n "$kohds" ] && [ -n "$ldhds" ] || bbfatal "R2K: hi_fb.ko sau load lipsesc din ${PN}"
	sed -i -e 's/^insmod hi_fb\.ko video="hi_fb:vram0_size:${HISI_HIFB_WQHD_VRAM0_SIZE}"$/insmod hi_fb.ko/' "$ldhds"
	[ "$(grep -c -x 'insmod hi_fb\.ko' "$ldhds")" = "1" ] || bbfatal "R2K: load din ${PN} nu are exact un rand 'insmod hi_fb.ko'"
	python3 -c 'import sys; d = open(sys.argv[1], "rb").read(); sys.exit(0 if any(bytes.fromhex(n) in d for n in sys.argv[2:]) else 1)' \
		"$kohds" a03500e30a0c52e3 0a0c52e33e0000ca041091e5a03500e3 a03500e3030058e10a0c5793 \
		|| bbfatal "R2K: hi_fb.ko din ${PN} nu e peticit pentru 2560x1440 (alta arhiva a producatorului: de citit din nou)"
	# Wi-Fi/Bluetooth intern: modulele trebuie sa fie in pachet si incarcate de load (altfel placa ramane fara Wi-Fi)
	for m in uwe5621_bsp_sdio uwe5621_wifi sprdbt_tty oled; do
		[ -n "$(find ${D} -path "*/modules/*/extra/$m.ko" | head -1)" ] || bbfatal "${PN}: lipseste $m.ko (alta arhiva a producatorului)"
		grep -q -x "insmod $m\.ko" "$ldhds" || bbfatal "${PN}: load nu mai incarca $m.ko (alta arhiva a producatorului)"
	done
}
