# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# exteplayer3 (ServiceApp, redarea 5002): HEVC din fluxuri TS pe HiSilicon. Masurat pe Viper 4K V20 cu un abonament real
# (13.11.2026): H.264 HD si 4K merg pe 5002, HEVC nu (decodorul placii deschis, 0 cadre, exteplayer3 la 97% procesor, nucleul:
# „pes start byte = 0 0 0” de sute de ori pe secunda). Scriitorul H.265 punea un octet 0 in plus intre antetul PES si date si
# antetul fara DTS; peticul il face ca pe cel H.264. Proba dupa constructie: Sky Sports 4K (HEVC Main 10, 2160p50) pe 5002 ->
# /proc/msp/vdec01 HEVC 3840x2160 cu cadre, fara „pes start byte” in dmesg; un canal H.264 tot pe 5002 neschimbat.
# SRCREV e AUTOREV in reteta: daca sursa se schimba si peticul nu se mai aplica, do_patch se opreste (se vede la constructie).
FILESEXTRAPATHS:prepend := "${THISDIR}/exteplayer3:"
SRC_URI:append = " file://0001-h265-ts-fara-octet-in-plus.patch"
# Blocarea receptorului la schimbarea canalului IPTV dupa o oprire a fluxului (0.8.0; Vu+ Solo SE, 26.11.2026):
# LinuxDvbStop dadea decodorul inapoi demux-ului (VIDEO_SELECT_SOURCE 0), iar firul FFMPEG, care dupa pauza refacea iesirea
# video (LinuxDvbSwitch), trimitea VIDEO_PLAY la 80 ms dupa, cand canalul PID al playpump-ului era deja eliberat: oops in
# driverul Vu+ inchis (NEXUS_P_HwPidChannel_GetStatus), lacatul driverului ramas luat, enigma2 blocat in stopService pana
# la butonul din spate. Peticul pune steagul "oprit" in sectiunea critica a opririi si refuza dupa el orice pornire,
# continuare, pauza, golire, incetinire, sincronizare si comutare a decodoarelor (dupa oprire procesul doar se inchide).
# Proba dupa constructie: IPTV pe 5002, opriri de flux (releul local), apoi schimbarea canalului: in dmesg niciun VIDEO_PLAY
# dupa VIDEO_SELECT_SOURCE 0 si niciun oops; in jurnalul exteplayer3 "output switch after stop ignored" cand s-a nimerit.
SRC_URI:append = " file://0002-linuxdvb-fara-pornire-dupa-oprire.patch"
# Ecranul negru la IPTV HLS in direct (0.8.0; EXP1, 28.11.2026, asistenta 827822, SF8008 0.7.9, camerele web BH Telecom):
# ffmpeg da uneori primul PTS audio mutat cu +2^33, iar pe cel video nu; ceasul PTS al lui exteplayer3 (include/pts_clock.h)
# lua sunetul ca baza si dadea imaginii un PTS negativ, deci INVALID: fiecare pachet video era sarit, decodorul nu primea nimic
# (10 porniri negre din 21 pe .134). Peticul aduce primul PTS al unei piste in aceeasi fereastra de 33 de biti ca baza.
# Proba dupa constructie: runda-0013/EXP1/proba_exp1.sh pe .134 (cele 7 camere, de 3 ori): 0 negre din 21; proba pe PC:
# runda-0013/EXP1/verifica_petice.sh (peticele 0001-0003 pe SRCREV si test_pts_clock.c).
SRC_URI:append = " file://0003-pts-clock-prima-pista-in-fereastra-33-biti.patch"
# HEVC cu codec data Annex B (0.8.0; skystar59, Vu+ Ultimo 4K, Soezcue TV 4K pe 5002 negru, 05.12.2026): cand codec data incepe cu
# 00 00 00 01, scriitorul h265.c nu intra nici pe ramura TS (cerea private_data[2] == 1) nici pe hvcC (PreparCodecData sarea peste),
# deci CodecData ramanea NULL si fiecare pachet video era aruncat. Peticul trimite datele Annex B direct la decodor (PES cu PTS si
# DTS) si pune o data, dupa pornire sau reset, VPS/SPS/PPS din codec data daca pachetul nu are VPS la inceput; hvcC si TS fara
# codec data raman neschimbate. Proba pe PC: teste/test_hev1112a_h265_annexb.py (pica pe 0001-0003, trece cu 0004).
SRC_URI:append = " file://0004-h265-annexb-codec-data-nu-arunca-pachete.patch"
SRC_URI:append = " file://0005-hls-read-current-segment-first.patch"
PR:append = ".hds7"
# SRCREV fixat (inainte in strat-60/recipes-local/exteplayer3/exteplayer3.bbappend, care avea acelasi nume si, pus PESTE
# acest fisier de pregateste-strat-60.sh, il inlocuia intreg: peticele 0001 si 0002, PR-ul si exteplayer3 cu extension_picky
# nu ajungeau in constructiile 6.0; feedul 0.7.9 are exteplayer3 ...-r0, fara .hds). Comiterea pachetelor ServiceApp probate
# pe 11.11.2026 (lucru-sesiune/paralel-1111/STADIU-A-SERVICEAPP.md); o comitere mai noua: SRCREV schimbat aici, peticele
# verificate cu runda-0013/EXP1/verifica_petice.sh si proba ServiceApp din nou (teste/proba_serviceapp_122.py).
SRCREV = "2f850bd73cad72e2f5151545a3b4511a3dfdf274"

# HLS cu segmente fara extensie (0.8.0): ffmpeg-ext 6.1 are extension_picky pornit in demuxerul HLS, deci exteplayer3 (5002,
# GT IPTV Player si orice plugin care il porneste) respingea fluxurile ale caror segmente n-au .ts in adresa ("Invalid data
# found when processing input"; de pilda canalele prin releul local 127.0.0.1:8897, /hls/<sursa>/<id>/<hash>), desi 4097 le
# reda. Probat pe un Octagon SF8008 al unui om: exteplayer3 ... -f extension_picky=0 porneste canalul, fluxurile cu .ts merg
# ca inainte. Binarul trece in ${libdir}/exteplayer3/ (in pachet prin FILES implicit), iar /usr/bin/exteplayer3 il porneste cu
# optiunea pusa dupa ale apelantului; restul argumentelor raman neatinse.
do_install:append() {
	install -d ${D}${libdir}/exteplayer3
	mv ${D}${bindir}/exteplayer3 ${D}${libdir}/exteplayer3/exteplayer3
	printf '#!/bin/sh\nexec %s/exteplayer3/exteplayer3 "$@" -f extension_picky=0\n' "${libdir}" > ${D}${bindir}/exteplayer3
	chmod 0755 ${D}${bindir}/exteplayer3
}
RDEPENDS:${PN}:append = " busybox"

# Toate aplicatiile primesc acelasi libavcodec, inclusiv AC-4, MPEG-H, AVS3 si VVC.
DEPENDS:remove = "ffmpeg-ext"
DEPENDS:append = " ffmpeg"
# configure.ac (SRCREV de mai sus) cere libudfread si opreste configurarea fara ea. Reteta din OE-A 6.0 o avea in DEPENDS;
# cea mai noua (FFmpeg comun, folosita la gtcombo) lasa numai "ffmpeg", iar libudfread nu vine pe alt drum in sysroot
# („configure: error: libudfread not found”, 14.12.2026). Pusa aici pentru orice mediu; in 6.0 e doar repetata.
DEPENDS:append = " libudfread"
RDEPENDS:${PN}:remove = "ffmpeg-ext-libs"
LDFLAGS:remove = "-L${STAGING_LIBDIR}/ffmpeg-ext -Wl,-rpath,/usr/lib/ffmpeg-ext -Wl,-rpath-link,${STAGING_LIBDIR}/ffmpeg-ext"
do_configure:append() {
    export PKG_CONFIG_PATH="${STAGING_LIBDIR}/pkgconfig:${PKG_CONFIG_PATH}"
}
