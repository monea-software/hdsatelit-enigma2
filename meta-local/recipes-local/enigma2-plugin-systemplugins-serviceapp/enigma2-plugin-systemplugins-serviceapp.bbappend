# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# NUMAI pentru stratul OE-Alliance 6.0 (pregateste-strat-60.sh il pune peste meta-local). ServiceApp (fluxurile 5001 si
# 5002) se face pentru FEEDUL imaginii, nu intra in imagine: se instaleaza din meniu. Reteta din meta-oe-alliance
# cere pachetul "enigma2", pe care stratul nostru il scoate din citire (BBMASK in conf/distro/hdsatelit.conf); aici se
# leaga de enigma2-hdsatelit, care pune in sysroot enigma2.pc si antetele (sigc++-3.0). Fara -std=c++11: reteta il
# adauga pentru orice distributie pe care nu o stie, iar antetele noastre cer C++17. Pachetul depinde de enigma2-ul
# modelului (PACKAGE_ARCH de masina, ca enigma2-hdsatelit), deci tine de masina, nu numai de procesor.
#
# 11.11.2026 (Sarcina A): sursa e ramura sig3 (sigc++ 3 fara macro-uri vechi), fixata, nu AUTOREV, plus peticul care o
# leaga de interfata enigma2-ului nostru (subtitrarile cu eWidget si tuplu Python, fara iTapService, iStreamBufferInfo,
# eConfigManager, alternativeurl). Peticul se face din nou cu lucru-sesiune/paralel-1111/unelte-a/porteaza_serviceapp.py
# daca se schimba SRCREV.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI = "git://github.com/oe-mirrors/serviceapp.git;branch=sig3;protocol=https \
           file://0001-serviceapp-enigma2-hdsatelit.patch \
           file://0002-serviceapp-hds-exteplayer3-solose.patch \
           file://0003-serviceapp-hds-fara-listdir-pe-flux.patch \
           file://0004-serviceapp-hds-exteplayer3-reconectare.patch \
           file://0005-serviceapp-hds-piste-fara-intrebari-repetate.patch \
           file://0006-serviceapp-hds-hls-audio-separat.patch \
           file://0007-serviceapp-hds-uri-live.patch \
           file://0008-serviceapp-hds-ff-error.patch \
           file://0008-serviceapp-hds-fara-jurnal-lungime.patch \
           "
# TDR3B: variante HLS cu port, ../, query si gazda relativa; seek refuzat fara durata pozitiva.
# 04.12.2026 (SVA0412A, dovedit de SLT0412A): cu 0007, evStart vine inaintea playerului si ServiceApp nu trimitea niciodata
# evSeekableStatusChanged, deci InfoBarSeek lasa tastele de salt, << >>, PAUZA si PLAY moarte tot filmul (MoviePlayer,
# MediaPlayer, MediaPlayer2). 0007 intreaba acum lungimea dupa pornirea playerului (250 ms 10 s, apoi 2 s pana la ~1 min) si
# trimite evSeekableStatusChanged cand e pozitiva; un flux in direct ramane nederulabil. PR r20; proba PC:
# teste/test_sva0412a_serviceapp_derulabil_080.py.
# 29.11.2026 (HLS3, AS283, Vu+ Solo 4K 0.8.0): un master cu un grup AUDIO extern referit ramane intreg pentru
# exteplayer3/gstplayer, inclusiv cand inlocuiesc servicemp3. Playerul alege video si audio asociat, cu toate limbile.
# Exploratorul continua sa aleaga variantele fara audio extern. PR r15; probe PC: test_jrn_hls3_audio_separat_080.py.
# 28.11.2026 (EXP1, asistenta 827822, SF8008 0.7.9): 0005 = listele de piste (sunet, subtitrari) nu se mai cer playerului la
# fiecare intrebare (o lista mai noua de 5 s se da din ce a trimis playerul singur), iar getterii scriu in jurnal numai cand se
# schimba raspunsul: hds-interfata.log nu mai primeste sute de randuri pe secunda pe IPTV si firul principal nu mai asteapta
# playerul de 15-20 de ori pe secunda. Verificarea aplicarii: runda-0013/EXP1/verifica_petice_serviceapp.sh. PR r12.
# 15.11.2026 (SSE, TODO 14.11 22:37): 0002 = pe Vu+ Solo SE IPTV implicit prin exteplayer3 ("inlocuieste servicemp3" si
# playerul exteplayer3, o singura data, numai daca omul nu a ales nimic in ServiceApp); se face din nou cu
# lucru-sesiune/paralel-1111b/runda-0013/SSE/fa_petic_0002.py daca se schimba SRCREV. PR r9 (dupa r8).
# 15.11.2026 (SAL, TODO 14.11 22:37): 0003 = getSubtitleList nu mai cauta subtitrari externe (access, listDir) pe adresa
# unui flux, numai pe caile de pe disc: fara "listDir(<adresa>) - error in opendir" in jurnal la fiecare cerere. Sursa
# pentru proba: lucru-sesiune/paralel-1111b/runda-0013/SAL/sursa-485bb98 (teste/test_sal_serviceapp_075.py). PR r10.
# 15.11.2026 (IRC, TODO 15.11 05:35): 0004 = exteplayer3 reface singur legatura unui flux viu de pe internet (http, https):
# "-f reconnect_streamed=1 -f reconnect_on_network_error=1 -f reconnect_delay_max=15", fiecare ca doua argumente (exteplayer3
# pune singur numai timeout si reconnect; reconnect_streamed numai cu -v). Sursa pentru proba:
# lucru-sesiune/paralel-1111b/runda-0013/IRC/sursa-485bb98 (teste/test_irc_serviceapp_reconectare_075.py). PR r11.
SRCREV = "485bb98ffc2496f7e313eb5a62fa90c7925ba7b0"
DEPENDS:remove = "enigma2"
DEPENDS:append = " enigma2-hdsatelit"
RDEPENDS:${PN}:remove = "enigma2"
# gstplayer: ServiceApp porneste gstplayer_gst-1.0 pentru 5001 (legatura facuta de pachetul gstplayer la instalare);
# reteta OE-A cere numai gstplayer2, care e alt program
# 14.11.2026 (SAP): enigma2-hdsatelit cel putin versiunea imaginii pentru care se construieste (serviceapp.so foloseste
# simbolurile binarului enigma2: pe o baza mai veche opkg aduce intai enigma2-hdsatelit din feed), dar NU exact o
# constructie: o republicare a lui enigma2-hdsatelit fara schimbari C++ (C74, c56b96f3f5) nu mai lasa ServiceApp
# neinstalabil. Reteta OE-A cere "enigma2" fara versiune; `=` din feedul 0.7.4 (r7) l-a pus de mana pregateste_sva.py,
# nu reteta. In feed e acum r7.1 (fa_feed_sap.py, `>=`), deci PR r8: o constructie noua trebuie sa fie mai noua pentru opkg.
# Daca enigma2-hdsatelit se schimba in C++ in aceeasi versiune, ServiceApp se reconstruieste odata cu el (PR + 1).
# 15.11.2026 (SVA, poarta 0.7.6): versiunea ramane (serviceapp.so pe un enigma2 mai vechi nu s-ar incarca), dar
# enigma2-hdsatelit tras de aici din Extensii (si cu "Actualizeaza toate") nu mai ramane pe jumatate: pkg_postinst-ul lui
# (meta-local/recipes-local/enigma2-hdsatelit, blocul NVK/SVA) cere interfetei pornite actualizarea rapida (tema si restul
# setului din feedul semnat, apoi repornirea interfetei). Orice reteta care cere enigma2-hdsatelit cu versiune se sprijina
# pe acelasi bloc (proba teste/test_sva_extensii_trag_imaginea_075.py).
# Keep the package built for this ABI newer than incompatible packages without an epoch.
PE = "1"
# Rebuilds for a new Enigma2 ABI must also upgrade an installed package with the same upstream revision.
PKGV = "${PV}+hds${DISTRO_VERSION}"
# 04.12.2026 (UNI0412C, la unirea in stratul r10): r20 e publicat pe feed din ramura sva0412a-strat; seria r10 il
# reface cu alta amprenta, deci PR r21, ca opkg sa vada o versiune mai noua decat r20 de pe feed.
PR = "r22"
# The ABI generation also covers rebuilds from the public source repository.
RDEPENDS:${PN}:append = " enigma2-hdsatelit (>= 0.8.0+git57) gstplayer"
CXXFLAGS:remove = "-std=c++11"
PACKAGE_ARCH = "${MACHINE_ARCH}"
# MOD2212A (24.12.2026, PUB2112A): g++ in gnu++ mode defines the word "mips" as 1 on MIPS, and hdsvtuner.h of the 0.8.2 image has a parameter with this name: ServiceApp did not compile on
# vuduo2 and the feed would have kept the one of 0.8.0, which falls beside the 0.8.2 interface (5001, 5002). Same source, same PR: this package was never published for 0.8.2 on MIPS.
CXXFLAGS:append:mipsel = " -Umips"
