SUMMARY = "Enigma2 pentru HDSatelit Image (Monea Software pentru HD Satelit)"
DESCRIPTION = "Interfata receptorului HDSatelit, derivata GPLv2 din codul enigma2 din 2011, adusa la Python 3.13."
HOMEPAGE = "https://hdsatelit.com"
LICENSE = "GPL-2.0-only"
# LICENSE trimite la LICENSE.GPLv2 (textul GPL), la LICENSE.original-2011 (licenta enigma2 de la care pornim) si la
# doc/REMOVED-FILES (ce s-a scos din sursa din 2011 din cauza licentelor): toate ajung in dosarul licentelor, deci si in
# lista licentelor din imagine
LIC_FILES_CHKSUM = "file://LICENSE;md5=730404357c1f5cc99e543a52ded00509 \
                    file://LICENSE.GPLv2;md5=eb723b61539feef013de476e68b5c50a \
                    file://LICENSE.original-2011;md5=c9e255efa454e0155c1fd758df7dcaf3 \
                    file://doc/REMOVED-FILES;md5=cfb879c065356d51fef90e986f5c49df"

# dependintele cerute de configure.ac din depozitul nostru
# GStreamer PORNIT (21.09.2026, pilot automat): servicemp3.cpp a fost portat de la GStreamer 0.10 la
# 1.0 (playbin2->playbin, GST_BUFFER_DATA/SIZE->gst_buffer_map, semnalele appsink new-buffer/pull-buffer
# -> new-sample/pull-sample, gst_tag_list_free->unref, plus un PyBuffer_FromMemory ramas din Python 2,
# inlocuit cu PyBytes_FromStringAndSize).
# gstreamer1.0/-plugins-base dau headerele + pkg-config module-le cerute de
# configure.ac (gstreamer-1.0, gstreamer-pbutils-1.0); pachetele RUNTIME sunt in hdsatelit-base.bb.
DEPENDS = " \
    freetype fribidi libdvbsi++ libpng libxml2 libsigc++-3 \
    jpeg giflib libwebp \
    gstreamer1.0 gstreamer1.0-plugins-base \
    python3 swig-native gettext-native \
    "
# DVD copiat, fara decriptare: antetele si bibliotecile pentru serviciul DVD (libdvdnav peste libdvdread; libdreamdvd
# reda pe decodorul placii). Serviciul vine mai tarziu prin actualizari, dar bibliotecile trebuie sa fie deja in
# imagine (hdsatelit-base): o actualizare prin pachete nu aduce biblioteci noi de sistem.
DEPENDS += "libdvdread libdvdnav libdreamdvd"
# PCX1112A: calculatorul x64 (marcajul hdspcdec) deseneaza prin SDL2 (lib/gdi/sdl.cpp) si decodeaza cu GStreamer software (lib/dvb/hdspcdecoder)
DEPENDS:append = "${@bb.utils.contains('MACHINE_FEATURES', 'hdspcdec', ' libsdl2 gstreamer1.0-plugins-good gstreamer1.0-plugins-bad', '', d)}"
# CI+ in enigma2 (lib/dvb_ci, din sursele GPL enigma2 OE-Alliance, commitul 29d951a6ec2e019680741efdad5ca7e7902b20e4,
# 12.11.2026): autentificarea si descifrarea CI+ folosesc libcrypto (OpenSSL 3, recipes-local/openssl). La rulare
# libcrypto3 vine singura (shlibs). Certificatele aparatului NU sunt in imagine: le pune omul in /etc/ciplus.
DEPENDS += "openssl"
# Accelerarea 2D pe placa (TDE HiSilicon, 25.09.2026, lotul accel-tde; 26.09.2026, lotul 1d al pilotului): pe
# MACHINE_FEATURES "hiaccel" (meta-dinobot u57.conf) --with-libhiaccel -> HAVE_HISILICON_ACCEL in lib/gdi/accel.cpp,
# care incarca libhiaccel.so (dinobot-libs-u57) cu dlopen la pornire, numai cand placa exista si setarea e pornita.
# Constructia NU cere biblioteca (fara DEPENDS, fara -lhiaccel, fara NEEDED in enigma2), iar la rulare e doar
# recomandata (RRECOMMENDS): fara ea, desenul ramane pe procesor. Pleaca PORNITA pe receptoarele care o au (fara niciun
# fisier); singura oprire e /etc/enigma2/hds-fara-accel (alegerea „Oprita” din setari sau din web, ssh, ori scris
# singur dupa o cadere cu placa folosita, dupa 2 reporniri la rand ale receptorului in primele 10 minute cu placa
# folosita, sau dupa 3 caderi in 10 minute dupa ce placa a lucrat). /etc/enigma2/hds-cu-accel nu mai inseamna nimic.

inherit autotools-brokensep pkgconfig python3native python3targetconfig

# sursa: depozitul git local /hds/hdsatelit-image, ramura main (dosarul enigma2/ al sursei publice, facut depozit
# git; vezi README.md). Pentru o constructie fixata, SRCREV poate primi comiterea acelui depozit in locul lui ${AUTOREV}.
SRC_URI = "git:///hds/hdsatelit-image;protocol=file;branch=main"
SRCREV = "${AUTOREV}"
PV = "0.8.2+git${SRCPV}"

# Compilatele cu hash verificat cer citirea sursei la fiecare import. Data
# comuna din staging pastreaza constructia reproductibila si permite Python
# sa verifice numai data/marimea; o sursa editata pe receptor se recompileaza.
SRC_URI += " file://hds-pyc-pornire.py"
HDS_PYC_ARGUMENTE ?= ""
HDS_PYC_ARGUMENTE:hdsflashmic = "-X no_debug_ranges"
PR:append:hdsflashmic = ".vzm1212a"
# PYC1512A: a treia valoare e limita SOURCE_DATE_EPOCH_FALLBACK; data din pachet e EPOCA_PYC fixa (vezi scriptul).
do_install:append() {
    ${PYTHON} ${HDS_PYC_ARGUMENTE} ${UNPACKDIR}/hds-pyc-pornire.py ${D} ${libdir}/enigma2/python ${SOURCE_DATE_EPOCH_FALLBACK} ${PYTHON_BASEVERSION}
}

# Orice cale persistenta noua trebuie acoperita de copia setarilor sau motivata in inventar.
do_configure:prepend() {
    ${PYTHON} ${S}/tools/verifica-copie-setari.py ${S} || bbfatal "inventarul copiei setarilor nu a trecut"
}

# --with-boxtype=${MACHINE}: configure.ac defineste HAVE_HISILICON pentru masinile HiSilicon (u57 si celelalte u5x/u4x,
# familia sf8008). Pe ele video0 si audio0 duc la acelasi player: lib/dvb/decoder.cpp pune atunci poza radio/RaSS pe
# playerul separat al pozei (sursa 0xff), fiindca sursa MEMORY reface playerul comun fara sunet. Poza ramane deschisa
# pana la poza urmatoare, pana la video adevarat pe orice decodor sau pana la zap (fara ceasul de 150 ms: VIDEO_STOP-ul
# lui ar inegri poza). Cere un configure.ac care stie optiunea: cu unul mai vechi constructia cade la do_configure
# (unknown-configure-option e in ERROR_QA). Invers, configure.ac cel nou se opreste singur daca vine --with-libhiaccel
# fara o masina HiSilicon sau nobox, iar do_configure:append de mai jos verifica rezultatul.
EXTRA_OECONF = " \
    ${@bb.utils.contains('MACHINE_FEATURES', 'hdspcdec', '--with-libsdl=yes', '--with-libsdl=no', d)} \
    --with-gstreamer=yes \
    --with-debug \
    --with-boxtype=${MACHINE} \
    ${@bb.utils.contains("MACHINE_FEATURES", "hiaccel", "--with-libhiaccel", "", d)} \
    "

# Paza pe masinile cu "hiaccel" (u57): constructia se opreste daca configure nu a ales calea HiSilicon a pozei; altfel
# imaginea iese si se instaleaza fara nicio eroare, iar radioul ramane fara sunet.
do_configure:append() {
	if ${@bb.utils.contains('MACHINE_FEATURES', 'hiaccel', 'true', 'false', d)}; then
		grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
			bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure sau masina lipseste din lista din configure.ac"
	fi
}

# Zgemma H9.2H SE / H9S SE (h9se), H9 COMBO / H9 TWIN (h9combo) si H9 TWIN SE (h9combose) (ZGA0412A, 04.12.2026; calea
# gasita de PUB0412A la H9 COMBO): ca ZGEMMA H8.2H SE mai jos, Hi3798MV200 cu driverele Airdigital, fara libreader si fara
# showiframe Dinobot, deci fara maparea de 34 611 200 o; cu paza, orice film, flux IPTV si poza radio ar fi refuzate.
# configure.ac din imaginea zga-h9se pune masinile in HAVE_HISILICON (nu in familia libreader). Randurile sunt aceleasi pe
# toate trei ramurile zga-h9*-strat si stau aici, nu langa h8se, ca unirea cu celelalte modele sa nu dea conflict.
CXXFLAGS:append:h9se = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:h9combo = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:h9combose = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:h9se() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: configure.ac nu stie masina (ZGA0412A, imaginea zga-h9*)"
}
do_configure:append:h9combo() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: configure.ac nu stie masina (ZGA0412A, imaginea zga-h9*)"
}
do_configure:append:h9combose() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: configure.ac nu stie masina (ZGA0412A, imaginea zga-h9*)"
}
# Zgemma H11.S / H11.2H (h11, Hi3798MV310; MDL2412A, 24.12.2026): the same closed Airdigital driver in four modules (h11_1..4.ko), no libreader
# and no Dinobot showiframe in the machine (h11.conf, airdigital-hisil-3798mv310.inc), so the same two things as on the H9 family.
CXXFLAGS:append:h11 = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:h11() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: configure.ac nu stie masina (MDL2412A, ramura mdl2412a a imaginii)"
}

# Primul Amiko Viper 4K (V10, masina viper4k, lotul imagine-060-v10; codul de la 0.6.3): pe el nu exista demonul
# Dinobot care mapeaza memoria pozelor si a filmelor (showiframe Amiko afiseaza un cadru si iese, platforma o tine
# libreader), deci paza scrierilor pe video0/audio0 din lib/dvb/hdspazavideo.h (maparea de 34 611 200 o in
# /proc/vmallocinfo) ar refuza orice film, flux IPTV si poza radio. HDS_FARA_MEMORIE_ES=1 face ca paza sa lase
# scrierile fara sa citeasca nimic. NUMAI pe viper4k: pe u57 si u571 (V20, V30, V40) CXXFLAGS ramane neschimbat, deci
# si paza. Paza de mai jos opreste constructia pe viper4k daca sursa nu mai stie macro-ul (comitere mai veche de 0.6.3);
# construieste-060.sh verifica in jurnalul do_compile ca macro-ul a ajuns la compilator pe viper4k si numai acolo.
CXXFLAGS:append:viper4k = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:viper4k() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
}
# Octagon SF8008 (masina sf8008, lotul imagine-060-sf8008): aceeasi platforma ca V10 (libreader, showiframe care numai
# afiseaza un cadru, fara maparea Dinobot), deci aceeasi paza oprita si aceeasi verificare; configure.ac pune sf8008 in
# HAVE_HISILICON.
CXXFLAGS:append:sf8008 = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:sf8008() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
}
# Octagon SX88V2 4K DUAL OS si SX988 4K DUAL OS (V19, 14.11.2026; masinile sx88v2 si sx988): aceeasi platforma ca SF8008
# (libreader: octagon-reader-<masina>; showiframe: octagon-showiframe-hisi3798mv300 si -hisi3798mv200advca au EXACT arhiva
# lui SF8008, sha256 8c691126...: programul care numai afiseaza un cadru), deci aceeasi paza oprita si aceeasi verificare.
# configure.ac pune sx88v2 si sx988 in HAVE_HISILICON; HAVE_HISILICON_LIBREADER le cere randul din V19/configure-ac-v19.patch.
CXXFLAGS:append:sx88v2 = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:sx988 = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:sx88v2() {
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON_LIBREADER pe ${MACHINE}: lipseste randul V19 din configure.ac"
}
do_configure:append:sx988() {
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON_LIBREADER pe ${MACHINE}: lipseste randul V19 din configure.ac"
}
# Qviart OG 2S 4K (OGS1712A, 17.12.2026; machine og2s4k): the same platform as the SF8008 (libreader: qviart-reader-og2s4k;
# showiframe: qviart-showiframe-hisi3798mv300 is EXACTLY the SF8008 archive, sha256 8c691126...), so the same guard switched
# off and the same check. configure.ac puts og2s4k in HAVE_HISILICON and, from the image branch ogs1712a, in
# HAVE_HISILICON_LIBREADER.
CXXFLAGS:append:og2s4k = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:og2s4k() {
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h without HAVE_HISILICON on ${MACHINE}: --with-boxtype=${MACHINE} did not reach configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h without HAVE_HISILICON_LIBREADER on ${MACHINE}: the og2s4k row of configure.ac is missing"
}
# Octagon SF8008 MINI 4K (masina sf8008m, lotul imagine-060-sf8008m): aceeasi platforma ca SF8008 (libreader,
# showiframe care numai afiseaza un cadru), deci aceeasi paza oprita si aceeasi verificare; configure.ac pune sf8008m in
# HAVE_HISILICON.
CXXFLAGS:append:sf8008m = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:sf8008m() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
}
# Uclan Ustym 4K PRO (masina ustym4kpro, lotul ustym4kpro): aceeasi platforma ca SF8008 (libreader, showiframe care
# numai afiseaza un cadru; driverele aceleasi afara de hi-dvb.ko, compilat din aceeasi sursa), deci aceeasi paza oprita
# si aceeasi verificare; configure.ac pune ustym4kpro in HAVE_HISILICON si in familia libreader.
CXXFLAGS:append:ustym4kpro = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:ustym4kpro() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON_LIBREADER pe ${MACHINE}: configure.ac nu stie masina in familia libreader"
}
# Uclan Ustym 4K S2 OTT X (machine ustym4ks2ottx, MDD1912B 19.12.2026): the hisi3798mv300 platform of SX88V2 in the Uclan
# layer (libreader: uclan-reader-ustym4ks2ottx; showiframe: uclan-showiframe-hisi3798mv300), so the same disabled guard
# and the same checks as sx88v2; configure.ac puts ustym4ks2ottx in HAVE_HISILICON and (MDD1912B) in the libreader family.
CXXFLAGS:append:ustym4ks2ottx = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:ustym4ks2ottx() {
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h without HAVE_HISILICON on ${MACHINE}: --with-boxtype=${MACHINE} did not reach configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h without HAVE_HISILICON_LIBREADER on ${MACHINE}: configure.ac does not know the machine in the libreader family"
}
# GigaBlue UHD TRIO 4K (masina gbmv200, modelul gbtrio4k, lotul modele-noi-0611): aceeasi platforma ca SF8008 si
# Ustym (libreader, showiframe care numai afiseaza un cadru, aceeasi arhiva showiframe; 93 din 105 fisiere ale driverelor
# identice cu cele Octagon sau Uclan), deci aceeasi paza oprita si aceeasi verificare; configure.ac pune gbmv200
# (--with-boxtype=${MACHINE}) in HAVE_HISILICON si in familia libreader.
CXXFLAGS:append:gbtrio4k = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:gbtrio4k() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON_LIBREADER pe ${MACHINE}: configure.ac nu stie masina in familia libreader"
}
# GigaBlue UHD TRIO 4K PRO (gbtrio4kpro, GBT0112A): aceeasi masina gbmv200, aceleasi drivere hi_* si acelasi libreader,
# deci aceleasi randuri (si acelasi pachet enigma2-hdsatelit_gbmv200 ca la Trio).
CXXFLAGS:append:gbtrio4kpro = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:gbtrio4kpro() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
	grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON_LIBREADER pe ${MACHINE}: configure.ac nu stie masina in familia libreader"
}
# ZGEMMA H8.2H Plus (masina h8, Hi3716MV430) si H8.2H SE (masina h8se, Hi3798MV200): drivere Airdigital din meta-airdigital,
# fara libreader si fara showiframe Dinobot, deci fara maparea de 34 611 200 o (/proc/vmallocinfo nu o are pe niciunul, citit
# pe receptoare 23.11.2026); cu paza, orice film, flux IPTV si poza radio ar fi refuzate. configure.ac pune h8 si h8se in
# HAVE_HISILICON, nu si in familia libreader. Randurile stau aici, nu intr-un .bbappend din meta-local: la constructia 6.0
# oe-build/strat-60 are recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bbappend si il inlocuieste pe cel cu acelasi nume
# (asa a iesit 0.7.8 pe H8 cu paza). PR r1: pachetul refacut din aceeasi sursa 0.7.8 trece peste cel publicat (-r0).
CXXFLAGS:append:h8 = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:h8se = " -DHDS_FARA_MEMORIE_ES=1"

# On these integrated players a failed tune must not start a still-picture
# session on video0. Keep the separate reader and picture daemons unchanged.
HDS_TUNE_FAILURE_OSD_MACHINES = "h8 h8se h9se h9combo h9combose multibox multiboxse multiboxpro pulse4k pulse4kmini"
# on the machine, so the value and the signatures of the other machines stay
HDS_TUNE_FAILURE_OSD_MACHINES:append:h11 = " h11"
CXXFLAGS:append = "${@' -DHDS_TUNE_FAILURE_OSD=1' if d.getVar('MACHINE') in d.getVar('HDS_TUNE_FAILURE_OSD_MACHINES').split() else ''}"
# REL80 (28.11.2026): 0.8.0 se publica cu imaginile intregi din lant (enigma2 0.8.0+git0+4d3bb21c95-r0) si cu o actualizare a
# bazei 0.8.0 din varful de dupa lant: PR r1 (r2 pe ZGEMMA) face pachetul nou sa treaca peste cel din imagine oricum ar iesi
# prefixul hash-ului git (opkg compara hash-ul ca text si cifre: 3f... ar fi mai vechi decat 4d...).
# UPD2 (28.11.2026): Actualizarea 2 de 0.8.0 (varful de dupa HBL3): PR r2 (r3 pe ZGEMMA) trece peste r1 din feed si r2 din imaginile ZGEMMA.
PR = "r7"
PR:append = ".ass1212g1"
PR:h8 = "r7"
PR:h8se = "r7"
PR:append:h8se = ".kod2"

# Keep the launcher's storage check identical to the H8 SE Media Center card.
do_install:append:h8se() {
    p=${D}${bindir}/enigma2.sh
    sed -i \
        -e 's/HDS_KODI_INTERN_MIN_KB:-524288/HDS_KODI_INTERN_MIN_KB:-32768/' \
        -e 's/HDS_KODI_INTERN_NOU_KB:-2097152/HDS_KODI_INTERN_NOU_KB:-65536/' \
        "$p"
    grep -q 'HDS_KODI_INTERN_MIN_KB:-32768' "$p" || bbfatal "Media Center: rezerva de lansare nu s-a aplicat"
    grep -q 'HDS_KODI_INTERN_NOU_KB:-65536' "$p" || bbfatal "Media Center: rezerva de lansare noua nu s-a aplicat"
}
# UPD2 (28.11.2026): PR-ul NU ajunge: opkg compara intai versiunea (PV), iar acolo hash-ul git e text: 0.8.0+git0+a1cb8819c8 iese
# MAI VECHI decat 0.8.0+git0+c5710f67b5 (a < c), deci actualizarea n-ar fi luat pachetul. Versiunea din pachet (PKGV) primeste
# numaratoarea git 1 in loc de 0: 0.8.0+git1+a1cb8819c8-r2 > 0.8.0+git0+c5710f67b5-r1. In 6.0 PV e 0.8.0+git, iar hash-ul il lipeste
# package_setup_pkgv ("+git${PRSERV_PV_AUTOINC}+<hash>", 0 fara server PR), deci numaratoarea se pune dupa el. Inceputul ramane
# 0.8.0+git (HdsActualizari arata omului partea dinaintea lui +git); PV ramane (AC_INIT, /etc/image-version, garda de mai jos).
# Actualizarea 3: git57 trece peste lotul verificat git56; PR r6 este comun modelelor.
# Actualizarea 3 reparata (b6041217d, publicata 02.12.2026) a iesit 0.8.0+git58+09d0464f69-r6. REV0212C (Actualizarea 5): git59,
# fiindca git57+7c9715ef5f si chiar git58+7c9715ef5f ies MAI VECHI decat git58+09d0464f69 (57 < 58; 7 < 09 ca numar), iar
# receptoarele cu Actualizarea 3 n-ar mai fi primit enigma2-hdsatelit (si limbile, YouTube, OAWeather, legate de EXTENDPKGV).
# r10 (Actualizarea 6, 04.12.2026): git60, fiindca git59+9d90dde593 (varful r10) iese MAI VECHI decat git59+94b15ae0fd al
# Actualizarii 5, care se publica (9 < 94 ca numar), iar receptoarele cu A5 n-ar mai fi primit enigma2-hdsatelit din A6.
# Cu git60, A6 trece peste A5 (si peste A3) oricum ar incepe hash-ul.
# Actualizarea 7 (UNI0912A, 09.12.2026): git61, fiindca varful unire-a7 (git60+<hash>) ar fi iesit MAI VECHI decat
# git60+ffd8ef9fdc al Actualizarii 6 pentru aproape orice inceput de hash; si peste git59+pf2 al Novaler (a24).
# Actualizarea 8 (UNI1012A, 10.12.2026; pus de FNC1012A): git62, din acelasi motiv fata de git61+77b839e110 al A7.
# Numerotarea veche ramane numai pentru 0.8.0; 0.8.1+git0 > 0.8.0+git62.
# UPC1312A/UNF1312A (13.12.2026), 0.8.1 refacuta: git1, fiindca 0.8.1+git0+<hash nou> ar iesi mai vechi decat
# 0.8.1+git0+918694ffb3 al imaginilor 0.8.1 de proba pentru aproape orice inceput de hash. Urmatoarea: git2.
python package_setup_pkgv:append() {
    v = d.getVar('PKGV', False)
    if v.startswith('0.8.1+git'):
        n = '+git1+'
    elif v.startswith('0.8.0+git'):
        n = '+git62+'
    else:
        return
    if '+git${PRSERV_PV_AUTOINC}+' in v:
        d.setVar('PKGV', v.replace('+git${PRSERV_PV_AUTOINC}+', n, 1))
    elif '+gitAUTOINC+' in v:
        d.setVar('PKGV', v.replace('+gitAUTOINC+', n, 1))
    else:
        bb.fatal('UPD2: PKGV fara +git<numar>+: %s' % v)
}
do_configure:append:h8() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || bbfatal "H8: lipseste decodorul HiSilicon"
	! grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || bbfatal "H8: libreader nu apartine acestui BSP"
}
do_configure:append:h8se() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || bbfatal "H8 SE: lipseste decodorul HiSilicon"
	! grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || bbfatal "H8 SE: libreader nu apartine acestui BSP"
}
# Novaler Multibox 4K, 4K SE si 4K PRO (masinile multibox, multiboxse, multiboxpro; Hi3798MV200, meta-maxytec; MBX0412A
# 04.12.2026): aceeasi lume ca H8 SE si H9 COMBO (drivere monolitice, fara libreader, fara hihalt, fara showiframe Dinobot,
# deci fara maparea pozelor si filmelor de 34 611 200 o): calea HiSilicon a lui enigma2 (configure.ac le pune in
# HAVE_HISILICON: poza radio, sunetul radio cu poza de fundal, inregistrarea si timeshift) si paza memoriei video oprita,
# altfel orice film, flux IPTV si poza radio ar fi refuzate (ca H8 in 0.7.8). Pana la MBX0412A erau construite pe calea
# generica (PUB0412A).
CXXFLAGS:append:multibox = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:multiboxse = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:multiboxpro = " -DHDS_FARA_MEMORIE_ES=1"
hds_paza_novaler() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || bbfatal "Novaler ${MACHINE}: lipseste decodorul HiSilicon (configure.ac)"
	! grep -q '^#define HAVE_HISILICON_LIBREADER 1' ${B}/enigma2_config.h || bbfatal "Novaler ${MACHINE}: libreader nu apartine acestui BSP"
}
do_configure:append:multibox() {
	hds_paza_novaler
}
do_configure:append:multiboxse() {
	hds_paza_novaler
}
do_configure:append:multiboxpro() {
	hds_paza_novaler
}

# Pachetul tine de masina, nu numai de procesor: configure primeste --with-boxtype=${MACHINE} (HAVE_HISILICON pe
# u5x/u4x: poza radio, alegerea demux-ului, inregistrarea citita fara blocare) si --with-libhiaccel dupa
# MACHINE_FEATURES. Cu arhitectura procesorului (cortexa15hf-neon-vfpv4) acelasi nume de pachet ar putea ajunge pe
# alta masina cortexa15 fara HiSilicon, din acelasi TMPDIR sau din acelasi feed. Pe masina, pachetul iese in
# deploy/ipk/${MACHINE_ARCH}/ (u57), iar dosarul de lucru e work/${MACHINE_ARCH}-oe-linux-gnueabi/.
PACKAGE_ARCH = "${MACHINE_ARCH}"

# TD8B: aplicatia nativa se poate scoate fara a sterge componentele interfetei.
PACKAGES =+ "${PN}-youtube"
SUMMARY:${PN}-youtube = "YouTube HD Satelit"
FILES:${PN}-youtube = " \
    ${libdir}/enigma2/python/Screens/HdsYouTube.* \
    ${libdir}/enigma2/python/Screens/__pycache__/HdsYouTube.* \
    ${libdir}/enigma2/python/Components/HdsYouTube.* \
    ${libdir}/enigma2/python/Components/HdsYouTubeDale.* \
    ${libdir}/enigma2/python/Components/__pycache__/HdsYouTube.* \
    ${libdir}/enigma2/python/Components/__pycache__/HdsYouTubeDale.* \
    "
RDEPENDS:${PN}-youtube = "${PN} (= ${EXTENDPKGV})"
# PUB2112A (22.12.2026): NO RREPLACES on ${PN}, here or in any package split from it. opkg 0.10 takes a package that replaces ${PN} for its
# successor: when it installs that small package it removes the whole old interface, and the new one comes much later (13 s on
# H8.2H SE, longer when more is downloaded in between). Internet or power lost then = a receiver without an interface; and the preinst
# below runs too late to save the language. The files move without it: every update from the menu uses --force-overwrite.
RRECOMMENDS:${PN} += "${PN}-youtube"

# CAN2212A (22.12.2026): an empty, transitional package. Up to 0.8.0 it had Components/Sources/OAWeather.py, which the OAWeather plugin
# has too, so each declared a conflict with the other: after a new image, putting the plugin of the user back would have removed a
# package of the image, and the reinstall refused it. The image now offers the name without a file (Components/Sources/__init__.py),
# therefore only the plugin has it. No image contains the package; it stays in the feed because the one of 0.8.0 depends on
# the exact version of enigma2-hdsatelit, so without a newer one the update of the image would be refused.
PACKAGES =+ "${PN}-oaweather-compat"
SUMMARY:${PN}-oaweather-compat = "Empty transitional package of HD Satelit"
FILES:${PN}-oaweather-compat = ""
ALLOW_EMPTY:${PN}-oaweather-compat = "1"
do_install:append() {
    # an older image tree still has the file: it must not reach enigma2-hdsatelit, where it would clash with the plugin again
    rm -f ${D}${libdir}/enigma2/python/Components/Sources/OAWeather.py*
}

FILES:${PN} += " \
    ${libdir}/enigma2 \
    ${datadir}/enigma2 \
    ${datadir}/fonts \
    ${datadir}/keymaps \
    ${datadir}/meta \
    ${sysconfdir}/image-version \
    "
# Receptoarele cu memorie interna mica (suprascrierea hdsflashmic, conf/distro/hdsatelit.conf; Vu+ Solo SE, lotul
# mips-solose, 06.11.2026): fiecare limba a interfetei (/usr/share/enigma2/po/<limba>, ~0,6 MB comprimata in UBIFS, 33 de
# limbi = ~19 MB) intra in pachetul ei, enigma2-hdsatelit-po-<limba>, in feedul imaginii; in imagine raman romana si
# engleza (hotararea lui Eduard, 06.11.2026: „pastrezi numai ce trebuie neaparat, de pilda romana si engleza”). O limba
# lipsa nu strica nimic: Components/Language.py ramane pe limba de dinainte („Selected language does not exist!”).
# Pachetul tine de masina (PACKAGE_ARCH mai jos), deci impartirea de aici nu ajunge pe masinile cu eMMC; acolo e cea de
# mai jos (imaginea mica).
PACKAGES_DYNAMIC += "^${PN}-po-.*"
# File manager is installed by default and can be removed from Extensions.
PACKAGES =+ "enigma2-plugin-extensions-hdsfisiere"
FILES:enigma2-plugin-extensions-hdsfisiere = "${libdir}/enigma2/python/Plugins/Extensions/HdsFisiere"
RDEPENDS:enigma2-plugin-extensions-hdsfisiere = "${PN}"
RRECOMMENDS:${PN} += "enigma2-plugin-extensions-hdsfisiere"
# ${PN}-po-toate (componenta hdsatelit-partea-doua, 06.11.2026 seara): un pachet gol care depinde de TOATE limbile facute
# aici, ca partea a doua de pe stick (hdsatelit-partea-doua-continut) sa le ceara fara sa stie lista; lista o da chiar
# impartirea de mai jos, deci o limba noua intra singura.
PACKAGES:append:hdsflashmic = " ${PN}-po-toate"
ALLOW_EMPTY:${PN}-po-toate = "1"
FILES:${PN}-po-toate = ""
python populate_packages:prepend:hdsflashmic () {
    dosar = d.expand('${datadir}/enigma2/po')
    limbi = do_split_packages(d, dosar, r'^([a-zA-Z_]+)$', d.expand('${PN}-po-%s'), 'Traducerea interfetei HD Satelit: %s',
        allow_dirs=True, prepend=True)
    if not limbi:
        bb.fatal('enigma2-hdsatelit: impartirea limbilor nu a facut niciun pachet po-*')
    d.setVar('RDEPENDS:' + d.expand('${PN}-po-toate'), ' '.join(sorted(limbi)))
    d.setVar('SUMMARY:' + d.expand('${PN}-po-toate'), 'Toate limbile interfetei HD Satelit (%d)' % len(limbi))
}
# LMB1: si pe modelele mari catalogul are pachet propriu, ca omul sa-l poata scoate
# din Extensii. Continutul initial ramane acelasi; imaginea mare cere explicit
# limbile native, nu prin dependinte ale interfetei (altfel ar reveni dupa stergere).
python populate_packages:prepend () {
    if 'hdsflashmic' not in (d.getVar('OVERRIDES') or '').split(':'):
        hds_limbi = do_split_packages(d, d.expand('${datadir}/enigma2/po'), r'^([a-zA-Z_]+)$',
            d.expand('${PN}-po-%s'), 'Traducerea interfetei HD Satelit: %s', allow_dirs=True, prepend=True)
        hds_numar = len((d.getVar('HDS_LIMBI_NATIVE') or '').split()) + int(d.getVar('HDS_LIMBI_FEED_NUMAR') or '0')
        if len(hds_limbi) != hds_numar:
            bb.fatal('LMB1: asteptate %d cataloage separate, sunt %d' % (hds_numar, len(hds_limbi)))
        # The files of the native catalogs were in ${PN} up to 0.8.0; no RREPLACES for that, see ${PN}-youtube above.
}
# LRS0912A (09.12.2026, unit in A7 de UNI0912A): romana si engleza NU mai sunt dependinte ale pachetului principal, pe
# niciun model (opkg refuza sa stearga un pachet de care depinde altul, iar o actualizare le-ar fi adus inapoi). Ele intra
# in imagine din hdsatelit-image.bb: pe modelele mari cu HDS_LIMBI_NATIVE, pe hdsflashmic cu IMAGE_INSTALL:append:hdsflashmic.
# Limba salvata si limba activa raman protejate in imagine (HdsLimbiFeed.protejat), deci se pot sterge numai cand meniul e in
# alta limba. Pe receptoarele de acum cataloagele sunt deja pachete separate instalate: scoaterea dependintei nu le sterge.
# PUB2112A (22.12.2026): not on the receivers written with the 0.8.0 image that take 0.8.2 from the menu: there the 15 native catalogs are
# files of this package, nothing asked for the separate ones, and the update removed them all (H8.2H SE, .102: menus in Arabic).
# hdsatelit-limbi-mari, empty and of one fixed version, recommends them: same transaction, and a removed language does not return.
RRECOMMENDS:${PN} += "${@'' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else 'hdsatelit-limbi-mari'}"

# LIMB2212 (22.12.2026, Eduard: English, not Romanian): a copy of the English catalog that stays in the main package on every model. The menus use
# it when neither the chosen language nor English has its package any more (Components/Language.py, ENGLEZA_REZERVA). Outside po/, so the split
# of the languages above does not take it. ~650 KB before the compression of the file system.
do_install:append() {
    install -m 0644 ${D}${datadir}/enigma2/po/en/LC_MESSAGES/enigma2.mo ${D}${datadir}/enigma2/engleza-rezerva.mo
}

# Marcaj comun retetei si codului Python, fara tabele de modele divergente.
HDS_LMB1_FLASH_MIC = "${@'1' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else '0'}"
do_install:append() {
    install -d ${D}${sysconfdir}
    printf '%s\n' '${HDS_LMB1_FLASH_MIC}' > ${D}${sysconfdir}/hds-limbi-feed
    printf '%s\n' '${HDS_COMPLETARI_AUTOMATE_STICK}' > ${D}${sysconfdir}/hds-completari-automate
}
FILES:${PN}:append = " ${sysconfdir}/hds-limbi-feed ${sysconfdir}/hds-completari-automate"
# Keep the model-specific list generated from the installed package graph on upgrades.
CONFFILES:${PN}:append = " ${sysconfdir}/hds-completari-automate"

# Afisajul color (hotararea A, 10.11.2026; PROIECT-IMAGINE-MICA.md 1c si 4e): /usr/share/enigma2/HDSatelit/afisaj-color
# (13,8 MB: pozele 480x320 si 400x240, orbita, fonturile) il folosesc numai receptoarele cu LCD color (HDS_AFISAJ_COLOR,
# conf/distro/hdsatelit.conf). Pe celelalte nimic nu citeste dosarul (meniul Afisaj, pagina web si vremea intreaba intai
# esteColor()), deci se sterge la constructie; pe Vu+ 4K ramane, si merge din prima secunda, fara internet.
#
# AFC1512A (15.12.2026): tableta sau telefonul ca afisaj color (/display, Components/HdsAfisajTableta.py) deseneaza ecranele
# LCD-ului de 800x480, marite, si pe receptoarele FARA LCD color (cererea lui Eduard pentru Viper 4K V20). Dosarul sters
# intreg lasa /display gol pe ele (vazut pe .122 si .132, 15.12). Raman deci numai pozele tabletei (HDS_AFISAJ_TABLETA:
# orbita/800x480 3,1 MB, fonturi 1,1 MB, 480x320/stari 2,1 MB pentru Personaj, ~6,3 MB), in pachetul ${PN}-afisaj-tableta:
# cerut de ${PN} pe receptoarele fara LCD color, iar pe cele cu memorie mica (hdsflashmic) pus automat pe stick
# (HDS_COMPLETARI_AUTOMATE_STICK in conf/distro/hdsatelit.conf), nu in memoria interna. Restul se sterge ca pana acum.
# Pe receptoarele cu LCD color dosarul intreg ramane in ${PN}, neschimbat.
HDS_AFISAJ_TABLETA = "orbita/800x480 fonturi 480x320/stari"
do_install:append() {
    if [ "${HDS_AFISAJ_COLOR}" != "1" ]; then
        c=${D}${datadir}/enigma2/HDSatelit/afisaj-color
        # FIN1412A: dosarul de lucru in ${D}, ca pseudo sa tina proprietarul (in ${WORKDIR} cp -a cadea cu Operation not permitted)
        p=${D}${datadir}/enigma2/HDSatelit/.afisaj-tableta-lucru
        rm -rf $p
        mkdir -p $p
        for d in ${HDS_AFISAJ_TABLETA}; do
            if [ ! -d $c/$d ]; then
                bbfatal "afisaj-color/$d lipseste: tableta n-ar avea ce desena pe ${MACHINE}"
            fi
            mkdir -p $p/$(dirname $d)
            cp -a $c/$d $p/$d
        done
        rm -rf $c
        mv $p $c
    fi
}
PACKAGES =+ "${PN}-afisaj-tableta"
SUMMARY:${PN}-afisaj-tableta = "HD Satelit: ecranele afisajului color pentru telefon sau tableta"
# PUB2112A: the preinst of hdsatelit-watchdog must run before the first package with files that moved (see its recipe)
RDEPENDS:${PN}-afisaj-tableta = "hdsatelit-watchdog (>= 0.1.0-r37)"
FILES:${PN}-afisaj-tableta = "${@'' if d.getVar('HDS_AFISAJ_COLOR') == '1' else '${datadir}/enigma2/HDSatelit/afisaj-color'}"
HDS_AFISAJ_TABLETA_PACHET = "${@'' if d.getVar('HDS_AFISAJ_COLOR') == '1' else '${PN}-afisaj-tableta'}"
HDS_AFISAJ_TABLETA_PACHET:hdsflashmic = ""
RDEPENDS:${PN}:append = " ${HDS_AFISAJ_TABLETA_PACHET}"

# /etc/image-version (in acest pachet, scris de Makefile.am din AC_INIT) si versiunea pachetului (PV, pusa de uneltele de
# constructie in copia stratului) trebuie sa spuna aceeasi versiune: pe 11.11.2026 o constructie 0.7.4 facuta dintr-o comitere
# cu AC_INIT inca 0.7.3 (49170cb328) a ajuns pe Octagon, iar receptorul a spus 0.7.3 (Despre, asistenta, CEC, uneltele) cu
# pachetul 0.7.4 instalat (UPD, 13.11.2026). Constructia se opreste acum in loc sa faca un astfel de pachet.
do_install:append() {
    v=$(sed -n 's/^imageversion=//p' ${D}${sysconfdir}/image-version)
    p=$(echo "${PV}" | sed 's/+.*//')
    [ -n "$v" ] || bbfatal "enigma2-hdsatelit: /etc/image-version fara imageversion="
    [ "$v" = "$p" ] || bbfatal "enigma2-hdsatelit: /etc/image-version spune $v (AC_INIT din configure.ac la ${SRCREV}), pachetul e ${PV}: AC_INIT si PV trebuie sa fie aceeasi versiune"
}

# NOF2112A (21.12.2026): an image built by the HD Satelit team says so in /etc/image-version; any other build made from this
# public source (allowed by the GPL) shows "Construcție neoficială" in About and in the assistance (Components/About.py,
# constructieOficiala). Only a label: nothing is blocked. The team's build environment sets HDS_CONSTRUCTIE, this recipe never
# does; the variable is used in this do_install alone, so its value changes the signature of no other recipe.
HDS_CONSTRUCTIE ?= ""
do_install:append() {
    if [ -n "${HDS_CONSTRUCTIE}" ]; then
        echo "constructie=${HDS_CONSTRUCTIE}" >> ${D}${sysconfdir}/image-version
    fi
}

# /usr/lib/enigma.info: Makefile.am il scrie la instalare, dar in imagine il scrie hds_enigma_info_rootfs (hdsatelit-image.bb,
# cu modelul receptorului), iar la actualizare postinst-ul de mai jos; pachetul nu-l da (o actualizare l-ar suprascrie cu unul
# fara model), deci se scoate aici, altfel QA installed-vs-shipped.
do_install:append() {
    rm -f ${D}${libdir}/enigma.info
}

# t2mi_decap (decapsulatorul T2-MI) sta sub python/Hds/DabT2/t2/bin: .debug-ul lui, altfel QA debug-files
FILES:${PN}-dbg += "${libdir}/enigma2/python/.debug ${libdir}/enigma2/python/*/.debug \
    ${libdir}/enigma2/python/Hds/DabT2/t2/bin/.debug"

# SoftCSA (0.7.4, lib/dvb/csaengine.cpp): canalele CSA-ALT (ICAM, Sky Deutschland) se descifreaza in software cu
# libdvbcsa (strat: libdvbcsa_git.bbappend, fixata la 6c459854, 1.2.0, cu dvbcsa_bs_key_set_ecm). Programul o incarca la rulare
# (dlopen, libdvbcsa.so.1): DEPENDS numai pentru ordinea constructiei si proba QA build-deps, RDEPENDS ca sa vina in
# imagine si la actualizare. Codul pune si semnul ${datadir}/hdsatelit/softcsa (data/Makefile.am): dupa el scriptul de
# pornire al modulelor de acces trece singur pe pmt_mode = 6 si extended_cw_api = 1.
DEPENDS += "libdvbcsa"
# :append, fiindca RDEPENDS:${PN} se pune mai jos cu "=" (lista modulelor Python)
# Semnalele de calibrare (IMG0212A, 02.12.2026): de la r1 sunt fisiere .xz, pe care numai codul de acum le despacheteaza, deci
# versiunea minima. Pe memoria mica (hdsflashmic, NAND de 256 MB) nu intra in imagine: ~4,6 MB necomprimabili in UBIFS, cand
# Solo SE avea 0.8.0 la 145,5 din 150 MiB; acolo se instaleaza la cerere din feed (regula 06.11.2026 a memoriei mici), iar
# ecranul spune ce pachet lipseste. Pe receptoarele care il au deja din Actualizarea 3, opkg upgrade il aduce la r1.
HDS_CALIBRARE_PACHET = "hds-calibration-assets (>= 1.0-r1)"
HDS_CALIBRARE_PACHET:hdsflashmic = ""
RDEPENDS:${PN}:append = " libdvbcsa ${HDS_CALIBRARE_PACHET} alsa-lib"
# Actualizarea 7 (UNI0912A, AS822): reparatia cron ajunge si pe receptoarele cu 0.8.0 prin hdsatelit-cron (busybox nu trece
# prin actualizarea din meniu); vezi recipes-local/hdsatelit-cron.
RDEPENDS:${PN}:append = " hdsatelit-cron"
RDEPENDS:${PN}:append = " alsa-utils-aplay hds-edge-tts ffmpeg"
# LST0912A (09.12.2026, unit in A7 de UNI0912A): curl din fabrica si pe receptoarele cu 0.8.0; pluginurile de liste (Levi45,
# SimpleZOOMPanel) il cer si, fara el, isi pornesc singure "opkg install curl" sau se opresc. E deja in feed.
# RRECOMMENDS, nu RDEPENDS: curl nu e inca in feedul 0.8.0 (numai libcurl4); daca lipseste dintr-un dosar, actualizarea trece.
RRECOMMENDS:${PN}:append = " curl"
FILES:${PN} += "${datadir}/hdsatelit/softcsa"

# Dreambox One si Two (meson64: masinile dreamone, dreamtwo; MES0412A, 04.12.2026): configure.ac le pune in
# HAVE_DREAMBOX_MESON (sunetul pe dreamaudio0 prin serviciul dreamaudiod, ceasul tsync, volumul in ALSA "Master" prin
# libasound de mai sus, numerele de flux meson64 cu H.265 22, poza cu VIDEO_SET_FRAME, iesirea video prin
# /sys/class/display). Fara el imaginea porneste, dar canalele ies fara sunet, iar H.265 si AVS fara imagine: constructia
# se opreste. dreamaudiod il cere bbappend-ul din recipes-local/dream-meson64 (ramura dmt0312a-strat).
do_configure:append:meson64() {
	grep -q '^#define HAVE_DREAMBOX_MESON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_DREAMBOX_MESON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure sau masina lipseste din lista din configure.ac"
	! grep -q '^#define HAVE_DREAMBOX_ION 1' ${B}/enigma2_config.h || bbfatal "${MACHINE}: ION Dream (Broadcom) nu e al acestui BSP"
	grep -q 'HDS_DREAM_VIDEO_SET_FRAME' ${S}/lib/dvb/hdsdreammeson.h || bbfatal "lib/dvb/hdsdreammeson.h lipseste: sursa e mai veche decat MES0412A"
}

# GT Media GT Combo (C20) si GTX Combo (C21), Amlogic SM1 (GTX1312A, 13.12.2026): configure.ac le pune in
# HAVE_DREAMBOX_MESON (sunetul prin gtx-dreamaudiod, acelasi serviciu ca la Dreambox One/Two) si in HAVE_HDS_AMLOGIC
# (imaginea canalului cadru cu cadru in /dev/amstream_vframe; video0 al placii decodeaza numai fisiere). Fara ele canalele
# ies negre si fara sunet: constructia se opreste.
RDEPENDS:${PN}:append:gtmedia-combo = " gtx-dreamaudiod"
do_configure:append:gtmedia-combo() {
	grep -q '^#define HAVE_DREAMBOX_MESON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_DREAMBOX_MESON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
	grep -q '^#define HAVE_HDS_AMLOGIC 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HDS_AMLOGIC pe ${MACHINE}: sursa e mai veche decat GTX1312A sau masina lipseste din configure.ac"
	grep -q 'COMANDA_PORNESTE_PORTUL' ${S}/lib/dvb/hdsamlogicframe.h || bbfatal "lib/dvb/hdsamlogicframe.h lipseste: sursa e mai veche decat GTX1312A"
}

# python3-cryptography: semnatura Ed25519 a actualizarilor (Components/HdsSemnatura.py); fara ea nicio actualizare
# semnata nu se instaleaza, deci se cere aici, nu se lasa pe seama altor pachete care o aduc intamplator. E reteta
# separata (nu vine din python3), deci si in DEPENDS: numai pentru ordinea constructiei si proba QA build-deps.
DEPENDS += "python3-cryptography"
RDEPENDS:${PN} = " \
    python3-core python3-codecs python3-xml python3-threading python3-fcntl python3-netclient python3-netserver \
    python3-shell python3-pickle python3-email python3-mime python3-misc python3-math \
    python3-json python3-crypt python3-compression python3-multiprocessing \
    python3-cryptography \
    python3-future python3-image python3-mmap python3-netifaces python3-pexpect python3-pillow python3-process \
    python3-puremagic python3-pyopenssl python3-pyusb python3-requests python3-six python3-treq python3-trio \
    python3-difflib \
    "

# python3-difflib (randul de sus): AutoTimer din feedul OE-Alliance il importa la pornire; pana la 0.7.3 venea prin pachetele
# OCR, iar in 0.7.4 (OCR la cerere) a plecat cu ele, deci se cere aici, ca celelalte biblioteci ale pluginurilor externe.

# Pluginurile externe: bibliotecile de mai sus (ultimele doua randuri) le pune OE-Alliance in toate imaginile, iar scripturile
# de instalare ale multor pluginuri cheama comanda „python”, care pe aceasta baza nu exista
FILES:${PN} += "${bindir}/python"
do_install:append() {
    install -d ${D}${bindir}
    ln -sf python3 ${D}${bindir}/python
}

# Load before plugins import ioctl, including in standalone Python helpers.
# A separate .pth leaves any existing sitecustomize module in place.
FILES:${PN} += "${PYTHON_SITEPACKAGES_DIR}/hds_dvb_ioctl.py ${PYTHON_SITEPACKAGES_DIR}/hds_dvb_ioctl.pth"
do_install:append() {
    case "${TARGET_ARCH}" in
        mips*)
            install -d ${D}${PYTHON_SITEPACKAGES_DIR}
            install -m 0644 ${S}/tools/hds_dvb_ioctl.py ${D}${PYTHON_SITEPACKAGES_DIR}/hds_dvb_ioctl.py
            echo 'import hds_dvb_ioctl' > ${D}${PYTHON_SITEPACKAGES_DIR}/hds_dvb_ioctl.pth
            ;;
    esac
}

# libhiaccel.so se incarca cu dlopen (nu e NEEDED): pachetul care o da e numai recomandat; in imagine vine oricum
# (dinobot-libs-u57 vine prin MACHINE_ESSENTIAL_EXTRA_RDEPENDS, vezi packagegroups/hdsatelit-base.bb; pe receptorul de proba e
# dinobot-libs-u57 20210604-r2)
RRECOMMENDS:${PN} += "${@bb.utils.contains("MACHINE_FEATURES", "hiaccel", "dinobot-libs-${MACHINE}", "", d)}"

# cheia aplicatiei OpenSubtitles (reteta hdsatelit-opensubtitles; SBR 15.11.2026): fisierul din care citeste
# Components/HdsSubtitrariInternet/surse/opensubtitles.py; pachet gol cand constructia nu are cheia
RRECOMMENDS:${PN} += "hdsatelit-opensubtitles"

# textele ajutorului (reteta hdsatelit-ajutor, pachet allarch separat): HELP pe orice ecran, Meniu > Informatii despre sistem >
# Ajutor si /ajutor in web (Components/HdsAjutor.py). Recomandat, nu cerut: intra in imaginile noi (imaginea instaleaza
# recomandarile) si vine la actualizarea din meniu odata cu enigma2-hdsatelit (opkg aduce recomandarile din feed; culegerea il
# are in COMUN), iar daca lipseste din feedul unei baze, actualizarea nu se opreste (fara el HELP arata lista tastelor, cu textele
# de rezerva din HdsAjutor.py). Pe hdsflashmic (Vu+ Solo SE NAND, memoria mica) nu: acolo raman lista tastelor si TEXT_LIPSA.
# REL8, 17.11.2026 (hotararea coordonatorului 20:25, varianta (a)).
RRECOMMENDS:${PN} += "hdsatelit-ajutor"
RRECOMMENDS:${PN}:remove:hdsflashmic = "hdsatelit-ajutor"

# dictionarul cautarii din meniu (reteta hdsatelit-cauta-dictionar, pachet allarch separat, CAU0512A 05.12.2026): cum cauta
# oamenii setarile, in limbile meniului; il citeste a doua trecere a „Cauta in meniu” (Components/HdsCautaSetari.py). Cerut explicit,
# ca inchiderea Depends a culegerii feedului sa-l pastreze. Pe hdsflashmic (memoria mica) nu.
RDEPENDS:${PN} += "hdsatelit-cauta-dictionar"
RDEPENDS:${PN}:remove:hdsflashmic = "hdsatelit-cauta-dictionar"

# PRB8 (22.11.2026): probele 0.7.7 (pachetele enigma2-plugin-hds-proba-*, puse de asistenta sau din Extensii) tin in
# /usr/lib/hds-proba/<cod>/vechi copiile fisierelor 0.7.7 si o paza care le pune la loc (la cadere, la 30 de minute fara
# confirmare, la `opkg remove` prin prerm). Paza pune la loc numai fisierele care au inca suma pusa de proba, dar multe
# fisiere ale probelor sunt IDENTICE in 0.7.8 (cbs1077, pcn6077, dcd6077, fwc4077, cur6077, m3q6077...): dupa actualizare
# un fisier 0.7.7 ar ajunge peste 0.7.8. De aceea, la actualizare, inainte ca opkg sa despacheteze pachetul nou si sa
# configureze pachetele ramase neconfigurate (o proba refuzata de paza veche ramane "unpacked" si opkg ii reia postinst-ul):
# pazele se opresc, scripturile probelor din info/ (preinst, postinst, prerm, postrm), S99hds-proba-* si copiile se sterg,
# deci nimic nu mai poate pune la loc fisiere 0.7.7. Fisierele probelor sunt ale lui enigma2-hdsatelit si le rescrie
# pachetul nou; un fisier al altui pachet (modulul de nucleu al unei probe) ramane cum l-a pus proba, cu un rand in jurnal.
# opkg rescrie status-ul din memorie la sfarsit, deci pachetele raman in lista pana la urmatoarea pornire a interfetei:
# numele lor raman in /etc/hds-probe-de-scos, iar tools/enigma2.sh le scoate cu `opkg remove` (fara niciun script).
# Un rand pentru fiecare proba in /home/root/logs/hds-actualizari.log. Numai pe receptor ($D gol); iese mereu cu 0.
# HDS_PROBE_USCAT=1 arata pe ecran ce ar face, fara nicio schimbare (proba pe receptor: scriptul extras din pachet).
# RPR8 (0.7.8): „Repară imaginea” reinstaleaza enigma2-hdsatelit cu ACEEASI versiune ca sa puna la loc fisierele sterse;
# atunci (HDS_REPARA_IMAGINEA=1 in mediul lui opkg, pus de Components/HdsActualizari.py) probele raman: nu e o versiune noua.
pkg_preinst:${PN}() {
# LMB1: migratia cataloagelor native din pachetul principal. Preinst este cel NOU,
# chiar cand instalarea este pornita de interfata veche, care nu stie de aceasta plasa.
# PUB2112A (22.12.2026): it saves nothing when another package of the same transaction has RREPLACES on this one: opkg 0.10 then removes
# the old package first and calls this script with "install", after the catalogs are gone (the reason why none has it any more).
# RCA2212A A2: keeping the old catalog never stops the update. A folder name in settings that is not UTF-8 (config.py writes its bytes
# as they are) ended this script with 1, at every try, and opkg left the package half installed with the new version.
if [ -z "$D" ] && [ "$HDS_PROBE_USCAT" != 1 ]; then
python3 - / <<'PY_LMB1' || rm -f /etc/enigma2/hds-limba-pastrata/*.nou
import os, re, shutil, sys
rad = sys.argv[1]
def cale(rel):
    return os.path.join(rad, rel)
try:
    with open(cale('etc/enigma2/settings'), encoding='utf-8', errors='replace') as f:
        randuri = f.read(1048576).splitlines()
except OSError:
    randuri = []
limba = next((r.split('=', 1)[1] for r in reversed(randuri) if r.startswith('config.osd.language=')), 'en_EN')
cod = limba.split('_', 1)[0]
if re.fullmatch('[a-z]{2,3}', cod):
    sursa = cale('usr/share/enigma2/po/' + cod + '/LC_MESSAGES/enigma2.mo')
    info = cale('var/lib/opkg/info/enigma2-hdsatelit-po-' + cod + '.list')
    if os.path.isfile(sursa) and not os.path.isfile(info):
        baza = cale('etc/enigma2/hds-limba-pastrata')
        os.makedirs(baza, exist_ok=True)
        shutil.copyfile(sursa, os.path.join(baza, 'catalog.mo.nou'))
        os.replace(os.path.join(baza, 'catalog.mo.nou'), os.path.join(baza, 'catalog.mo'))
        with open(os.path.join(baza, 'limba.nou'), 'w', encoding='utf-8') as f:
            f.write(cod)
        os.replace(os.path.join(baza, 'limba.nou'), os.path.join(baza, 'limba'))
PY_LMB1
fi
if [ -n "$HDS_REPARA_IMAGINEA" ] && [ -z "$D" ]; then
	{ mkdir -p /home/root/logs && echo "$(date '+%Y-%m-%d %H:%M:%S') [probe] repara imaginea: aceeasi versiune, probele raman" >> /home/root/logs/hds-actualizari.log; } 2>/dev/null || true
fi
if [ -z "$D" ] && [ -f /var/lib/opkg/status ] && [ -z "$HDS_REPARA_IMAGINEA" ]; then
( set +e
U=
[ "$HDS_PROBE_USCAT" = 1 ] && U=1
I=/var/lib/opkg/info
jurnal() {
	r="$(date '+%Y-%m-%d %H:%M:%S') [probe 0.7.7] $*"
	if [ -n "$U" ]; then
		echo "$r"
	else
		mkdir -p /home/root/logs
		echo "$r" >> /home/root/logs/hds-actualizari.log
	fi
	}
fa() {
	if [ -n "$U" ]; then echo "  (uscat) $*"; else "$@"; fi
	}
nume=$(sed -n 's/^Package: \(enigma2-plugin-hds-proba-[a-z0-9.+-]*\)$/\1/p' /var/lib/opkg/status)
dosare=$(ls -d /usr/lib/hds-proba/*/ 2>/dev/null)
s99=$(ls /etc/rc?.d/S??hds-proba-* 2>/dev/null)
if [ -n "$nume$dosare$s99" ]; then
	# 1. pazele (numai paza.py din /usr/lib/hds-proba; reincarcarea modulelor, init 4 ... init 3, se lasa sa termine)
	paze=
	for p in /proc/[0-9]*; do
		case "$(tr '\0' ' ' < $p/cmdline 2>/dev/null)" in
		*/usr/lib/hds-proba/*/paza.py*)
			pid=$(basename $p)
			paze="$paze $pid"
			fa kill -TERM $pid 2>/dev/null
			;;
		esac
	done
	if [ -n "$paze" ] && [ -z "$U" ]; then
		sleep 1
		for pid in $paze; do kill -KILL $pid 2>/dev/null; done
	fi
	jurnal "actualizare: probele 0.7.7 se scot, fisierele raman cele ale versiunii noi (pachete: $(echo $nume | wc -w), paze oprite:$paze)"
	# 2. un rand pentru fiecare proba (info/<pachet>.list: "cale<TAB>mod" pe fiecare rand)
	for d in $dosare; do
		st=nepusa
		if [ -f $d/stare.json ]; then
			st=scoasa
			grep -q '"activa": true' $d/stare.json && st=activa
			grep -q '"confirmata": true' $d/stare.json && st="$st, confirmata"
		fi
		altele=
		case "$st" in
		activa*)
			for t in $(awk -F'"' '/"tinta":/ { print $4 }' $d/stare.json | sort -u); do
				awk -F'\t' -v t="$t" '$1 == t { g = 1; exit } END { exit !g }' $I/enigma2-hdsatelit.list 2>/dev/null ||
					altele="$altele $t"
			done
			;;
		esac
		if [ -n "$altele" ]; then
			jurnal "proba $(basename $d): $st; ramane cum l-a pus proba (alt pachet decat enigma2-hdsatelit):$altele"
		else
			jurnal "proba $(basename $d): $st"
		fi
	done
	# 3. nimic nu mai porneste paza la pornire si nimic nu mai pune la loc la `opkg remove`
	for f in $s99; do
		fa rm -f $f
	done
	for n in $nume; do
		fa rm -f $I/$n.preinst $I/$n.postinst $I/$n.prerm $I/$n.postrm
		[ -n "$U" ] || echo $n >> /etc/hds-probe-de-scos
	done
	fa rm -rf /usr/lib/hds-proba
	fa rm -f /tmp/hds-proba-*.log
	[ -n "$U" ] || sync
fi
) || true
fi
true
}

# Urmarirea pornirii (tools/hds-rezerva.sh) priveste ca pornire in dubiu orice pornire fara semnul
# /etc/hds-interfata-pornita. O instalare prin actualizare din meniu inseamna ca interfata a mers pe receptor, deci
# semnul se pune atunci (numai pe receptor: la constructia imaginii $D e plin si nu se face nimic).
pkg_postinst:${PN}() {
# PUB2112A (22.12.2026): the line hdsatelit-watchdog puts in opkg.conf for the duration of the update from 0.8.0 (see its preinst)
if [ -z "$D" ] && grep -q '^option force_overwrite 1$' /etc/opkg/opkg.conf 2>/dev/null; then
	sed -i '/^option force_overwrite 1$/d' /etc/opkg/opkg.conf || true
fi
# NOV0512A (05.12.2026, AS492/AS521): pe placile HiSilicon cu decodorul Dolby al producatorului (Novaler, ZGEMMA H9, Pulse) MULTI se
# incarca in procesul driverului numai la pornirea receptorului. Daca dupa actualizare decodorul exista, nu e incarcat de niciun
# proces si OpenSSL 1.0 din /usr/lib/hisilicon nu mai cere stiva executabila, blocul scrie SEMN_DRIVER_NOU cu boot_id-ul de acum,
# iar meniul reporneste RECEPTORUL (nu numai interfata). Acelasi bloc ca in pachetele din feedul 0.8.0 a19 (NOV0512A/nov_petice.py).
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
B=$(cat /proc/sys/kernel/random/boot_id 2> /dev/null || true)
[ -n "$B" ] || exit 0
S=/etc/enigma2/hds-driver-nou.json
mkdir -p /etc/enigma2
if printf '{"boot_id": "%s", "pachete": ["maxytec-libs-3798mv200"], "ora": %s}\n' "$B" "$(date +%s)" > "$S.tmp" && mv -f "$S.tmp" "$S"; then
	jurnal "decodorul MULTI nu e incarcat la pornirea de acum: cer repornirea completa a receptorului ($S)"
fi
) || true
fi
# HDS repornire Dolby NOV0512A sfarsit
# TD2: remove the obsolete native YouTube trial entry, now part of the image.
# YTN1Proba cleanup begin
if [ -e "$D${libdir}/enigma2/python/Plugins/Extensions/YTN1Proba" ] || [ -L "$D${libdir}/enigma2/python/Plugins/Extensions/YTN1Proba" ]; then
	rm -rf -- "$D${libdir}/enigma2/python/Plugins/Extensions/YTN1Proba"
fi
# YTN1Proba cleanup end
# HdsAuto2530 cleanup begin
# Varianta integrata in reglajele video inlocuieste proba HDS din AS442.
if [ -e "$D${libdir}/enigma2/python/Plugins/Extensions/HdsAuto2530" ] || [ -L "$D${libdir}/enigma2/python/Plugins/Extensions/HdsAuto2530" ]; then
	rm -rf -- "$D${libdir}/enigma2/python/Plugins/Extensions/HdsAuto2530"
fi
# HdsAuto2530 cleanup end
# Catalogul salvat la migrare revine inainte sa poata reporni interfata. Un catalog
# nou instalat din pachetul limbii are prioritate si nu este suprascris.
if [ -z "$D" ]; then
    python3 ${libdir}/enigma2/python/Components/HdsLimbiFeed.py || true
fi
if [ -z "$D" ] && [ -f /etc/hdsatelit-model ] && [ ! -f /etc/hds-interfata-pornita ]; then
	printf 'imagine=actualizare\n' > /etc/hds-interfata-pornita
fi
# SoftCSA: modulul de acces isi potriveste pmt_mode / extended_cw_api dupa semnul ${datadir}/hdsatelit/softcsa numai cand
# porneste. Cand semnul vine prima oara cu o actualizare (fara repornirea receptorului), modulul ales porneste din nou, pe
# fundal, abia dupa ce interfata noua serveste /tmp/.listen.camd.socket (alt proces enigma2 decat cel de la instalare):
# repornit cat ruleaza inca interfata veche, modulul ar trece pe pmt_mode 6 fara nimeni la soclu si nu s-ar mai descifra
# nimic pana la repornirea interfetei. Se asteapta cel mult 30 de minute; altfel potrivirea o face modulul la urmatoarea
# lui pornire. /etc/hds-softcsa-semn tine minte ca s-a facut (in imaginea construita se pune de la inceput).
if [ -n "$D" ]; then
	[ -f $D${datadir}/hdsatelit/softcsa ] && touch $D${sysconfdir}/hds-softcsa-semn
elif [ -f ${datadir}/hdsatelit/softcsa ] && [ ! -f ${sysconfdir}/hds-softcsa-semn ]; then
	touch ${sysconfdir}/hds-softcsa-semn
	if [ -x ${sysconfdir}/init.d/softcam ]; then
		# || true: scriptul ruleaza cu set -e, iar pidof fara proces da 1 (actualizarea terminata la pornire, golul
		# dintre interfata veche si cea noua); fara el postinst-ul iesea cu eroare si bucla se oprea chiar la repornire
		vechi=$(pidof enigma2 || true)
		( i=0
		while [ $i -lt 900 ]; do
			acum=$(pidof enigma2 || true)
			if [ -S /tmp/.listen.camd.socket ] && [ -n "$acum" ] && [ "$acum" != "$vechi" ]; then
				${sysconfdir}/init.d/softcam restart
				break
			fi
			sleep 2
			i=$((i + 1))
		done ) > /dev/null 2>&1 < /dev/null &
	fi
fi
# /usr/lib/enigma.info (numele si versiunea imaginii pentru pluginurile OE-Alliance si pentru listele de pornire multipla ale
# altor imagini) il scrie numai reteta imaginii, deci dupa o actualizare prin pachete ramanea pe versiunea imaginii scrise
# (Octagon, 13.11.2026: imgversion='0.7.1' cu 0.7.4 instalata). La instalarea pe receptor se pun la zi NUMAI imgversion si
# compiledate, din /etc/image-version al acestui pachet; restul cheilor raman, iar checksum se socoteste din nou, ca la reteta
# imaginii (md5 al randurilor de deasupra). La constructia imaginii ($D plin) nu se face nimic: acolo il scrie reteta imaginii.
if [ -z "$D" ] && [ -f ${libdir}/enigma.info ] && [ -f ${sysconfdir}/image-version ]; then
	v=$(sed -n 's/^imageversion=//p' ${sysconfdir}/image-version | tr -cd '0-9.')
	b=$(sed -n 's/^imagebuild=//p' ${sysconfdir}/image-version | tr -cd '0-9')
	if [ -n "$v" ] && [ -n "$b" ]; then
		# ZRO1 (21.11.2026): imageversion is kept current too, and a file written before 0.7.8 (no model= line) gets the
		# receiver identity that hds_enigma_info_rootfs (hdsatelit-image.bb) writes in new images: brand, displaybrand,
		# displaymodel (rules name split like HdsCommon._model_din_reguli, so the name on screen does not change),
		# imageversion, model (OpenMultiBoot 1.3 skips images without it). Nothing added when a value is missing.
		# Match keys like Converter/HdsCommon._kv_file: ignore case and surrounding whitespace.
		# awk terminates every retained line, including an unterminated last line before new keys are appended.
		( f=${libdir}/enigma.info
		awk -v version="$v" -v build="$b" -v quote="'" '
			{
				key = $0
				sub(/=.*/, "", key)
				gsub(/^[[:space:]]+|[[:space:]]+$/, "", key)
				key = tolower(key)
				if (index($0, "=")) {
					if (key == "checksum") next
					if (key == "imgversion" || key == "imageversion") { print key "=" quote version quote; next }
					if (key == "compiledate") { print key "=" quote build quote; next }
				}
				print
			}' $f > $f.hds-nou &&
		if ! grep -q -i "^[[:space:]]*model[[:space:]]*=" $f.hds-nou && [ -f ${sysconfdir}/hdsatelit-model ]; then
			n=$(sed -n 's/^model=//p' ${sysconfdir}/hdsatelit-model | head -n 1 | tr -cd 'A-Za-z0-9 ._+()-' |
				sed -e 's/^ *//' -e 's/ *$//' | cut -c1-60)
			m=$(printf '%s' "$n" | sed -e 's/^[^ ]* *//' -e 's/ *$//')
			o="${@''.join(c for c in (d.getVar('BRAND_OEM') or '') if c.isalnum() or c in '_.-')}"
			k="${@''.join(c for c in (d.getVar('MACHINE') or '') if c.isalnum() or c in '_.-')}"
			# each key only when it is MISSING: values already in the file (written by the owner or by another package)
			# stay exactly as they are; model= comes last, so a second run finds it and adds nothing
			if [ -n "$m" ] && [ -n "$k" ] && [ -n "$o" ]; then
				for c in "brand=$o" "displaybrand=${n%% *}" "displaymodel=$m" "imageversion=$v" "model=$k"; do
					grep -q -i "^[[:space:]]*${c%%=*}[[:space:]]*=" $f.hds-nou || printf "%s='%s'\n" "${c%%=*}" "${c#*=}" >> $f.hds-nou
				done
			fi
		fi &&
			printf 'checksum=%s\n' "$(md5sum < $f.hds-nou | cut -d ' ' -f 1)" >> $f.hds-nou &&
			chmod 0644 $f.hds-nou && mv -f $f.hds-nou $f ) || rm -f ${libdir}/enigma.info.hds-nou
	fi
fi
# 0.7.6 (NVK, 15.11.2026; SVA, poarta 0.7.6; TODO 15.11 07:00 (agent_tv)): instalat pe alta cale decat Actualizari (o
# extensie din Extensii care il cere, ca ServiceApp "enigma2-hdsatelit (>= versiunea)", "Actualizeaza toate", opkg scris de
# mana), pachetul venea singur, fara tema si fara restul setului, si lasa interfata veche pornita peste fisierele noi:
# modulele Python incarcate la pornire raman vechi, cele incarcate mai tarziu sunt noi, si un ecran cade (Vu+ Solo 4K,
# 15.11.2026: KeyError 'agent_tv' in Setari navigator). Postinst-ul e codul NOU care ruleaza pe orice cale, si cand opkg e
# pornit de Extensii vechi (0.7.5 -> 0.7.6), deci de aici se termina actualizarea. Actualizari reporneste singura interfata
# (semnul ei /etc/enigma2/hds-actualizare.in-curs sau pachetele din /tmp/hds-actualizare in linia de comanda a lui opkg):
# atunci nimic. Altfel, pe fundal, dupa ce nu mai ruleaza niciun opkg (cel mult 20 de minute) si daca merge inca acelasi
# enigma2: i se cere interfetei pornite actualizarea rapida a paginii web (POST /api/updates-quick, si in 0.7.5: cauta in
# feedul semnat, pune tema si restul setului, apoi reporneste interfata pe calea sigura; pe o inregistrare in curs asteapta
# sau intreaba pe televizor). Se urmareste cat lucreaza ea (GET /api/updates, "rapid": true, cel mult 30 de minute); daca
# s-a oprit fara repornire (nimic de pus, alta lucrare in curs), se cere numai repornirea interfetei
# (POST /api/acceleration-restart = TryQuitMainloop 3), afara de cazul in care omul a raspuns Nu pe televizor. Portul si cheia
# paginii, din setarile receptorului; nimic nu se scrie in jurnal.
if [ -z "$D" ] && [ -f ${sysconfdir}/hdsatelit-model ]; then
	vechi=$(pidof enigma2 || true)
	prin_actualizari=
	[ -f ${sysconfdir}/enigma2/hds-actualizare.in-curs ] && prin_actualizari=1
	for p in $(pidof opkg || true); do
		grep -q hds-actualizare /proc/$p/cmdline 2>/dev/null && prin_actualizari=1
	done
	if [ -n "$vechi" ] && [ -z "$prin_actualizari" ]; then
		( sleep 5
		# opkg liber si dupa inca 5 s (Extensii poate porni mai multe opkg unul dupa altul); actualizarea rapida nu porneste
		# cat tine altul lacatul lui opkg
		i=0
		while [ $i -lt 600 ]; do
			if pidof opkg > /dev/null; then
				sleep 2
			else
				sleep 5
				pidof opkg > /dev/null || break
			fi
			i=$((i + 1))
		done
		[ "$(pidof enigma2 || true)" = "$vechi" ] || exit 0
		[ -f ${sysconfdir}/enigma2/hds-actualizare.in-curs ] && exit 0
		port=$(sed -n 's/^config\.plugins\.hdswebcontrol\.port=//p' ${sysconfdir}/enigma2/settings | tr -cd '0-9')
		cheie=$(sed -n 's/^config\.plugins\.hdswebcontrol\.token=//p' ${sysconfdir}/enigma2/settings | tr -cd 'A-Za-z0-9_-')
		gazda=127.0.0.1
		[ -n "$port" ] && [ "$port" != 80 ] && gazda=127.0.0.1:$port
		# The files are new, but the same GUI process can still expose the previous layout.
		web_paths="${HDS_WEB_PATHS_TABLE:-${datadir}/enigma2/web-paths-english.tsv}"
		web_legacy=
		web_old_uri() {
			hds_old=$(awk -F '	' -v target="$1" '$2 == target { print $1; exit }' "$web_paths" 2>/dev/null || true)
			case "$hds_old" in /api/*) ;; *) return 0 ;; esac
			case "$hds_old" in *[!A-Za-z0-9/_-]*) return 0 ;; esac
			printf '%s\n' "$hds_old"
		}
		web_uri() {
			if [ -n "$web_legacy" ]; then
				hds_old=$(web_old_uri "$1")
				if [ -n "$hds_old" ]; then printf '%s\n' "$hds_old"; return 0; fi
			fi
			printf '%s\n' "$1"
		}
		web_post() {
			hds_target=$1
			hds_path=$(web_uri "$hds_target")
			if wget -q -O /dev/null --header "Origin: http://$gazda" --post-data= "http://$gazda$hds_path?token=$cheie"; then return 0; fi
			[ -z "$web_legacy" ] || return 0
			hds_path=$(web_old_uri "$hds_target")
			[ -n "$hds_path" ] && [ "$hds_path" != "$hds_target" ] || return 0
			if wget -q -O /dev/null --header "Origin: http://$gazda" --post-data= "http://$gazda$hds_path?token=$cheie"; then web_legacy=1; fi
			return 0
		}
		# Origin ca o pagina a receptorului (paza cererilor straine din HdsWebControl/asociere.py)
		web_post "/api/updates-quick"
		s=
		i=0
		while [ $i -lt 180 ]; do
			sleep 10
			[ "$(pidof enigma2 || true)" = "$vechi" ] || exit 0
			hds_status=$(web_uri "/api/updates")
			s=$(wget -q -O - --header "Origin: http://$gazda" "http://$gazda$hds_status?token=$cheie" 2>/dev/null || true)
			# fara raspuns (pagina ocupata o clipa) se mai asteapta; numai "rapid": false opreste urmarirea
			case "$s" in
			''|*'"rapid": true'*|*'"rapid":true'*) ;;
			*) break ;;
			esac
			i=$((i + 1))
		done
		[ $i -lt 180 ] || exit 0
		[ "$(pidof enigma2 || true)" = "$vechi" ] || exit 0
		[ -f ${sysconfdir}/enigma2/hds-actualizare.in-curs ] && exit 0
		case "$s" in
		*'"rapid_pas": "refuzata"'*|*'"rapid_pas":"refuzata"'*) exit 0 ;;
		esac
		web_post "/api/acceleration-restart"
		) > /dev/null 2>&1 < /dev/null &
	fi
fi
true
}

# Current paths and the previous GUI layout during an in-place package upgrade.
do_install:append() {
    install -d ${D}${datadir}/enigma2
    install -m 0644 ${S}/doc/web-paths-english.tsv ${D}${datadir}/enigma2/web-paths-english.tsv
}

# La scoaterea pachetului (fara semnul SoftCSA dupa el) modulul porneste din nou si revine pe pmt_mode = 0; altfel ar
# ramane pe 6, iar fara /tmp/.listen.camd.socket nu s-ar mai descifra nimic. opkg nu cheama postrm-ul pachetului vechi la
# o actualizare sau la o intoarcere pe o versiune mai veche: acolo potrivirea o face modulul la urmatoarea lui pornire.
pkg_postrm:${PN}() {
if [ -z "$D" ] && [ ! -f ${datadir}/hdsatelit/softcsa ] && [ -f ${sysconfdir}/hds-softcsa-semn ]; then
	rm -f ${sysconfdir}/hds-softcsa-semn
	[ -x ${sysconfdir}/init.d/softcam ] && ( sleep 3; ${sysconfdir}/init.d/softcam restart ) > /dev/null 2>&1 < /dev/null &
fi
true
}

# Optional image plugins have separate ownership so normal opkg removal can persist.
# The default image keeps both through recommendations; the user's update choice can ignore them individually.
PACKAGES:prepend = "enigma2-plugin-extensions-mediascanner enigma2-plugin-extensions-hdscutlisteditor enigma2-plugin-systemplugins-diseqctester "
FILES:enigma2-plugin-extensions-mediascanner = "${libdir}/enigma2/python/Plugins/Extensions/MediaScanner"
FILES:enigma2-plugin-extensions-hdscutlisteditor = "${libdir}/enigma2/python/Plugins/Extensions/HdsCutListEditor"
RDEPENDS:enigma2-plugin-extensions-mediascanner = "${PN}"
RDEPENDS:enigma2-plugin-extensions-hdscutlisteditor = "${PN}"
SUMMARY:enigma2-plugin-extensions-mediascanner = "MediaScanner"
DESCRIPTION:enigma2-plugin-extensions-mediascanner = "Automatic media actions for connected storage. Optional plugin supplied with the image."
SUMMARY:enigma2-plugin-extensions-hdscutlisteditor = "Recording cut editor"
DESCRIPTION:enigma2-plugin-extensions-hdscutlisteditor = "Edit recording markers and cuts. Optional plugin supplied with the image."
RRECOMMENDS:${PN} += "enigma2-plugin-extensions-mediascanner enigma2-plugin-extensions-hdscutlisteditor"

# The extended DiSEqC test is optional; tuner configuration and normal scanning remain in the core.
FILES:enigma2-plugin-systemplugins-diseqctester = "${libdir}/enigma2/python/Plugins/SystemPlugins/DiseqcTester"
RDEPENDS:enigma2-plugin-systemplugins-diseqctester = "${PN}"
SUMMARY:enigma2-plugin-systemplugins-diseqctester = "Extended DiSEqC test"
RRECOMMENDS:${PN} += "enigma2-plugin-systemplugins-diseqctester"
do_install:append() {
    install -d ${D}${datadir}/hdsatelit
    git -C ${S} rev-parse HEAD > ${D}${datadir}/hdsatelit/enigma-source
}
FILES:${PN} += "${datadir}/hdsatelit/enigma-source"

# Qviart DUAL 4K UHD (V11, 13.11.2026; masina dagsmv200, MACHINEBUILD dual, meta-dags): HiSilicon Hi3798MV200 fara demonul
# Dinobot care mapeaza memoria pozelor (platforma o tine app_init, din dags-reader-hisi3798mv200; showiframe e cel generic
# OE-Alliance, care afiseaza un cadru, pune singur sursa DEMUX la loc si iese), deci aceeasi paza oprita ca pe SF8008.
# configure.ac pune dagsmv200 (--with-boxtype=${MACHINE}) in HAVE_HISILICON; NU in familia libreader (masina nu are
# libreader, iar showiframe-ul ei nu lasa video0 pe MEMORY), deci nicio verificare HAVE_HISILICON_LIBREADER.
CXXFLAGS:append:dagsmv200 = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:dagsmv200() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || \
		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES (codul V10 e de la 0.6.3): pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || \
		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: --with-boxtype=${MACHINE} nu a ajuns la configure"
}

# AB-COM PULSe 4K (pulse4k) si PULSe 4K MINI (pulse4kmini) (PUB0512C, 05.12.2026): ca Zgemma H9 si ZGEMMA H8.2H SE, Hi3798MV200
# fara libreader si fara showiframe Dinobot, deci fara maparea de 34 611 200 o; cu paza, orice film, flux IPTV si poza radio ar fi
# refuzate. Constructiile din 05.12 (imaginea a2aafe051, stratul 4829f78be) erau pe calea generica si fara macro; configure.ac din
# imaginea pub0512c-pulse-hisi pune masinile in HAVE_HISILICON. Randurile stau la coada, ca unirea cu celelalte modele sa nu dea conflict.
CXXFLAGS:append:pulse4k = " -DHDS_FARA_MEMORIE_ES=1"
CXXFLAGS:append:pulse4kmini = " -DHDS_FARA_MEMORIE_ES=1"
do_configure:append:pulse4k() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || 		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || 		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: configure.ac nu stie masina (PUB0512C, imaginea pub0512c-pulse-hisi)"
}
do_configure:append:pulse4kmini() {
	grep -q 'HDS_FARA_MEMORIE_ES' ${S}/lib/dvb/hdspazavideo.h || 		bbfatal "lib/dvb/hdspazavideo.h nu stie HDS_FARA_MEMORIE_ES: pe ${MACHINE} filmele ar fi refuzate"
	grep -q '^#define HAVE_HISILICON 1' ${B}/enigma2_config.h || 		bbfatal "enigma2_config.h fara HAVE_HISILICON pe ${MACHINE}: configure.ac nu stie masina (PUB0512C, imaginea pub0512c-pulse-hisi)"
}

# Pull the client with panel updates. Small NAND builds install it from the feed on external storage.
HDS_FTP_WEB = "hds-ftp-web"
HDS_FTP_WEB:hdsflashmic = ""
RDEPENDS:${PN}:append = " ${HDS_FTP_WEB}"

# STU2112A: NMC2012A moved the 2K artwork of the theme to a package of its own. A new package reaches the receivers updated from
# the menu only as a dependency of an updated one (RSC2012A), otherwise they would lose the 2K pictures. The Vu+ Solo keeps it
# on the stick (files/hds-nand-mica-vusolo.txt).
HDS_SKIN_2K = "hdsatelit-skin-2k"
HDS_SKIN_2K:vusolo:hdsflashmic = ""
RDEPENDS:${PN}:append = " ${HDS_SKIN_2K}"

# STU2112A: the one-time repair of the restore after a full 0.8.1 image (RSC2012A: plugins lost from the copy, the chosen module).
# A new package reaches the receivers updated from the menu only as a dependency of an updated one.
RDEPENDS:${PN}:append = " hds-reparatie-restaurare"

# LOT2212T (22.12.2026): the full image backup on NAND (HdsCopieNand.MODELE: exactly these four) reads the kernel with nanddump and
# builds the root with mkfs.ubifs and ubinize. The rows were in the .bbappend of meta-local, which strat-60 replaces (same path), so
# no 0.8.0 or 0.8.1 image had the tools and the screen refused the backup. +0.36 MiB of UBIFS (with liblzo2), measured on Solo2.
# Recommended, like curl: the packages are not in the 0.8.0 feed, and an update from the menu must not stop when they are missing.
RRECOMMENDS:${PN}:append:vusolose = " mtd-utils mtd-utils-ubifs"
RRECOMMENDS:${PN}:append:vusolo2 = " mtd-utils mtd-utils-ubifs"
RRECOMMENDS:${PN}:append:vuduo2 = " mtd-utils mtd-utils-ubifs"
RRECOMMENDS:${PN}:append:vuzero = " mtd-utils mtd-utils-ubifs"
