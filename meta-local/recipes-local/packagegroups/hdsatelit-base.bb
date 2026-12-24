SUMMARY = "Pachetele imaginii HDSatelit"
DESCRIPTION = "Baza OE-Alliance, driverele masinii, enigma2 HDSatelit si feedul propriu de actualizari."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PV = "0.1.0"
PR = "r4.hsp1.ztt1"

PACKAGE_ARCH = "${MACHINE_ARCH}"
inherit packagegroup
ALLOW_EMPTY:${PN} = "1"

# O copie veche poate restabili executabilul fara libpcsclite.so.1, inainte sa existe retea.
# Pe arhitecturile feedului extern includem doar biblioteca, fara pcscd si ccid.
HDS_PCSC_LIB = "${@bb.utils.contains_any('TUNE_PKGARCH', 'cortexa15hf-neon-vfpv4 cortexa7hf-vfp mips32el aarch64', 'pcsc-lite-lib', '', d)}"

# driverele masinii (dinobot-dvb-modules, dinobot-libs, dinobot-hihalt, partitii...) vin prin
# MACHINE_ESSENTIAL_EXTRA_RDEPENDS din packagegroup-core-boot
#
# openssh-sftp-server (20.09.2026): SFTP prin dropbear-ul deja existent. Dropbear are deja suport SFTP
# compilat implicit (DROPBEAR_SFTPSERVER 1, SFTPSERVER_PATH "/usr/libexec/sftp-server" -- vezi
# default_options.h din sursa dropbear) -- doar binarul sftp-server lipsea din imagine, acum adaugat aici.
# NU exista niciun dropbear_%.bbappend: argumentul "-r" al dropbear e deja folosit pentru cheia de gazda
# RSA (vezi /etc/init.d/dropbear), nu e liber pentru calea sftp-server -- SFTP se activeaza doar prin
# prezenta binarului la calea compilata mai sus, nu printr-un argument de pornire nou.
# Detalii cu dovezi: STADIU-PROIECT-IMAGINE.md, sectiunea 20.09.2026 "Acces FTP prin SFTP".
#
# vsftpd: FTP pe portul 21, ca in imaginile OE-Alliance, cu utilizatorul root si parola receptorului (aceeasi ca la SSH
# si SFTP), numai din reteaua de acasa; setarile in recipes-local/vsftpd (vsftpd.conf, /etc/pam.d/vsftpd).
#
# python3-twisted-core/-web (20.09.2026): HdsWebControl (interfata web proprie, scrisa de la zero pe
# twisted.web, cf. AGENTS.md) NU pornea deloc pe imaginea compilata -- jurnalul arata "[HdsWebControl] nu
# am putut porni: No module named 'twisted'" (gasit intr-un test pe hardware real). Cauza: pachetul lipsea
# cu totul din imagine, desi codul (plugin.py) chiar importa `twisted.web`/`twisted.internet`, doar cu
# import intarziat (in interiorul functiilor, nu la nivel de modul, de-aici de ce py_compile trecea
# oricum). Reteta `python3-twisted` (25.5.0) exista deja in stratul comun (`meta-openembedded/meta-python`,
# cu patch-uri OE-Alliance deja aplicate), impartita pe subpachete -- adaugate explicit doar cele doua
# chiar folosite de codul nostru (`-core` pentru `twisted.internet.reactor`, `-web` pentru
# `twisted.web.resource`/`server.Site`), nu pachetul meta intreg (ar aduce si `-mail`/`-conch`/`-words`
# etc., nefolosite). Detalii cu dovezi: STADIU-PROIECT-IMAGINE.md, sectiunea 20.09.2026 "HdsWebControl nu
# pornea -- twisted lipsea".
#
# ethtool (20.09.2026): gasit lipsa cu totul din manifest la investigarea bug-ului de retea de pe primul
# flash real (eth0 "deconectat" desi cablul/DHCP pareau OK). Cod propriu, clean-room, in hdsatelit-image:
# `lib/python/Components/Network.py` (self.ethtool_bin = "ethtool", getLinkState) si
# `lib/python/Screens/NetworkSetup.py` (cauta literal "Link detected: yes" in iesirea comenzii) folosesc
# NECONDITIONAT binarul `ethtool` ca sa decida daca interfata e "conectata" in ecranul de retea. Fara
# binar, comanda esueaza ("not found"), textul de iesire nu contine niciodata "Link detected: yes", deci
# ecranul arata "deconectat" INDIFERENT daca IP-ul chiar s-a obtinut prin DHCP la nivel de sistem de
# operare -- un bug real, separat de starea reala a retelei. Detalii cu dovezi: STADIU-PROIECT-IMAGINE.md,
# sectiunea 20.09.2026 "bug real de retea (eth0) pe primul boot REAL de pe flash".
#
# hdsatelit-watchdog (21.09.2026): plasa de siguranta pentru pornirea NATIVA de pe flash -- receptorul de
# test s-a blocat complet la o scanare de satelit (fir de kernel, ex. "dvb_demux_release"), fara SSH, fara
# telecomanda, doar scoaterea din priza a mers. Proces separat, cu linie proprie "respawn" in /etc/inittab
# (vezi sysvinit-inittab_2.88dsf.bbappend din acest strat), care hraneste watchdogul hardware confirmat pe
# receptor (/dev/watchdog, driver sp805-wdt, 60s) cat timp enigma2 e sanatos si opreste hranirea la un
# blocaj CONFIRMAT -- daca sistemul ingheata complet (inclusiv acest paznic), contorul hardware forteaza
# oricum o repornire dura, garantat, independent de orice software. Testat izolat pe hardware real (ambele
# ramuri). Detalii, sursa driverului si dovada: STADIU-PROIECT-IMAGINE.md, sectiunea 21.09.2026.
#
# gstreamer1.0-* (21.09.2026, pilot automat): servicemp3.cpp a fost portat la GStreamer 1.0 si compilat
# cu succes (enigma2-hdsatelit.bb, DEPENDS+EXTRA_OECONF) -- fara pachetele RUNTIME de aici, binarul ar porni
# dar orice incercare de redare locala/flux ar cadea cu "failed to create GStreamer pipeline". Alegere
# deliberata, cf. rigorii cerute (la fel ca la ofgwrite/twisted):
#   - gstreamer1.0-plugins-base: elementele de baza (playbin, decodebin, typefind, audio/video-convert) --
#     fara ele playbin nici nu se poate crea.
#   - gstreamer1.0-plugins-good: demultiplexoare/parsoare pentru containere comune fara probleme de licenta
#     (matroska, avi, qtdemux/isomp4 pentru MP4) -- acopera formatele cele mai intalnite la fisiere locale.
#   - gstreamer1.0-plugin-dvbmediasink: sink-ul hardware pentru acest SoC (u57/cortexa15hf-neon-vfpv4,
#     confirmat deja compilat in stratul comun, cf. investigatiei din STADIU-PROIECT-IMAGINE.md) -- foloseste
#     ACELASI lant de decodare hardware ca televiziunea live, nu decodare pe procesor.
# Din gstreamer1.0-plugins-bad si -ugly intra numai subpachetele alese, niciodata umbrelele (care ar aduce decodoare
# cu brevete sau licente nepotrivite):
#   - -ugly-asf: desface fisierele .wmv, .wma si .asf (video VC-1/WMV9 la decodorul placii, sunetul WMA 1/2 la
#     gstreamer1.0-libav); -bad-mpegpsdemux: .mpg si .vob (MPEG-PS; licenta dubla MPL 1.1 sau LGPL, aleasa LGPL);
#     -bad-mpegtsdemux: TS din fisiere si IPTV; -bad-opusparse: Opus in TS (opusdec e deja in -base);
#     -bad-videoparsersbad: parserele video (MPEG-2, H.264, H.265, VC-1) pentru fisiere; -ugly-dvdsub: subtitrarile
#     DVD din .vob (dvdsubparse lipeste pachetele; desenul il face decodorul propriu din enigma2);
#   - gstreamer1.0-libav, peste FFmpeg-ul imaginii, din COD1 (27.11.2026) cel al OE-A intreg (recipes-local/ffmpeg):
#     toate decodoarele FFmpeg pe procesor, pentru formatele pe care placa nu le ia (WMA, ALAC, TrueHD, DTS, AC-4,
#     H.266/VVC ...); formatele placii raman pe placa.
# Formatele pe care nu le acopera nici acestea, nici -good si dvbmediasink nu se redau (esec clar, cu numele
# formatului pe ecran).
#
# DVD copiat (dosar VIDEO_TS sau fisier .iso), fara decriptare: libdvdread (cu peticul din recipes-local/libdvdread,
# fara incarcarea bibliotecii de decriptare), libdvdnav (navigarea si meniurile) si libdreamdvd (redarea pe decodorul
# placii, GPL-2.0-or-later). Bibliotecile vin acum in imagine, desi serviciul DVD din enigma2 vine mai tarziu prin
# actualizari: o actualizare prin pachete nu poate aduce biblioteci noi de sistem.
#
# exFAT pe stick-uri si discuri: fuse-exfat (montarea prin FUSE, nucleul nu are driver exFAT) si exfatprogs (mkfs.exfat,
# fsck.exfat); amandoua GPL-2.0, specificatia exFAT e publica.
# NTFS pe toate masinile (0.7.5): ntfs-3g (GPL-2.0, reteta noastra recipes-local/ntfs-3g-ntfsprogs, cu libntfs-3g; fara
# ntfsprogs), citire si scriere prin FUSE. Pana acum il trageau numai inlocuirile modulului comercial tntfs (HiSilicon:
# dinobot, octagon, airdigital ...), iar pe Vu+ si celelalte /etc/filesystems cerea ntfs-3g fara sa-l aiba: un disc NTFS
# nu se monta deloc (Vu+ Ultimo 4K, asistenta 199875). Nucleele au FUSE: CONFIG_FUSE_FS=y in defconfig-urile OE-Alliance
# (fuseblk in /proc/filesystems pe Ultimo 4K), =m numai la Dreambox, unde masina cere kernel-module-fuse (dreambox.inc,
# dreambox-arm.inc); niciun defconfig nu-l are oprit. Pachetele au ~215 KB comprimati pe ARM. Montarea ramane cea de pana
# acum: mount -t auto ajunge la ajutorul mount.ntfs-3g.
#
# VPN: openvpn, wireguard-tools si kernel-module-tun. Pornirea ramane la om (ecranul VPN din enigma2); imaginea nu
# porneste nicio conexiune singura. Modulul WireGuard din afara nucleului si utilitarele FUSE cu setuid nu
# intra (BAD_RECOMMENDATIONS in hdsatelit-image.bb): nucleul are WireGuard, iar montarea FUSE se face ca root.
#
# Modulele Python mici cerute de pluginurile altor echipe (06.11.2026, lotul module-lipsa-071): python3-sqlite3, python3-xmlrpc si
# python3-zoneinfo din biblioteca standard (libsqlite3-0 si tzdata sunt deja in imagine), python3-tmdbsimple, python3-backports-lzma,
# python3-mutagen. Pragul: cel mult 1 MB pe disc cu tot ce trag dupa ele si cerute de cel putin doua pluginuri diferite; impreuna
# ~1,3 MB pe disc (masurat pe pachetele noastre, lucru-sesiune/oe-60/module-lipsa-071/INVENTAR.md). Fara ele cad la incarcare, in
# emulator, EPGImport si EPGExport (backports.lzma), SerienRecorder, MediaPlayer2 si SubsSupport (xmlrpc), Jukebox, WebradioFS, YAMP si
# MerlinMusicPlayer (sqlite3), M3U IPTV (zoneinfo), TMDB si BMediaCenter (tmdbsimple); mutagen il declara 5 pluginuri de muzica si
# filme. Cele mari si cele cerute de un singur plugin stau in feedul de pluginuri externe (oe-build/module-feed.txt), de unde imaginea
# le instaleaza singura la cerere (Components/HdsModuleLipsa.py). Randul lor e separat de cel al lotului tamiciav7
# (python3-multiprocessing, in lista de jos), ca unirea sa fie curata.
#
# hdsatelit-feed: /etc/opkg/hdsatelit-feed.conf, canalul public al actualizarilor prin pachete (DISTRO_FEED_URI din
# hdsatelit.conf).
#
# Codorul MPEG-2 pentru ecranul de pornire NU vine dintr-un pachet: e al nostru, scris in imagine
# (lib/gdi/mpeg2intra.cpp, un cadru I MPEG-2, brevetele au expirat in 2018), chemat prin lib/gdi/emvi.cpp si
# lib/gdi/ecranpornire.cpp. Asa poza utilizatorului devine ecran de pornire fara niciun pachet nou: ffmpeg
# ar fi insemnat 24 MB masurati pe pachetele acestei masini, iar mjpegtools inca un pachet de compilat.
# Probat pe calculator: 14 probe trecute, inclusiv poze de telefon intoarse, PNG cu paleta si fisiere stricate.
#
# hds-ocr + hds-ocr-modele (25.09.2026 seara, odata cu legatura din lib/gui/esubtitle.cpp): subtitrarile DVB citite ca
# text cand „Mărirea subtitrărilor DVB" = OCR (Components/HdsOcrSubtitrari.py). hds-ocr e procesul separat legat de
# libtesseract (Apache-2.0; enigma2 vorbeste cu el numai prin socket), pornit la cerere, fara script de init;
# hds-ocr-modele aduce modelele tessdata_fast ale celor 8 limbi cu cele mai multe subtitrari DVB (23,9 MB,
# /usr/share/hds-ocr/tessdata) si lista celor care se descarca la cerere (Components/HdsOcrModele.py).
# tesseract/leptonica vin din meta-oe cu bbappend-urile de pe PC (fara motorul vechi, fara OpenMP, fara biblioteci de
# formate); detalii si ce se probeaza: lucru-sesiune/ocr-dvb/cloud/PENTRU-PC.md.
#
# glibc-gconv-* (subtitrarile filmelor): pistele de subtitrare text din MKV care nu sunt UTF-8 (Windows-1250, ISO-8859-2,
# ISO-8859-15/16, UTF-16) se convertesc de GStreamer prin iconv, care are nevoie de modulele gconv ale limbii (~48 KB
# impreuna). Fisierele de subtitrare de langa film nu au nevoie de ele: le citeste Python.
#
# hds-navigator (0.2.6, etapa N1 a navigatorului web): navigatorul web pe televizor, functie a imaginii, pornit numai
# la cerere din meniu (Media > Navigator web), din interfata web (/navigator) si pentru interfata web a camului.
# Lansatorul nostru (recipes-local/hds-navigator) pe WPE WebKit 2.54 (recipes-local/wpewebkit), desen direct pe
# /dev/fb0, fara Wayland, fara video in WebKit, fara JIT. Prin dependente aduce: libwpewebkit-2.0-1 (cu WPEWebProcess
# si WPENetworkProcess), ICU 77 cu datele filtrate la limbile meniului (recipes-local/icu), libsoup 3, libepoxy
# (recipes-local/libepoxy), woff2 si brotli, libwebp, libxslt, libgcrypt, libxkbcommon si fonturile DejaVu Sans si
# Serif. Imaginea nu are feed online, deci navigatorul sta in imagine si nu se mai ofera instalarea lui. Marimea
# masurata la constructie: lucru-sesiune/pilot-26-09/hbbtv/n1-n2/progres.md.
#
# hdsatelit-noduri (0.2.7, lotul hbbtv-receptor-027): `mdev -s &` din S06hotplug.sh (initscripts, meta-oe-alliance) pune la
# fiecare pornire, dupa udev, root:root 0660 pe toate nodurile din /dev, si pe /dev/null, /dev/urandom, /dev/tty, /dev/ptmx.
# Navigatorul HbbTV ruleaza ca hdsnav si cadea cu SIGABRT (GLib nu putea deschide /dev/null). Scriptul S42 al pachetului
# asteapta mdev si pune la loc numai null/zero/full/random/urandom 0666, tty/ptmx 0666 root:tty si fb0/mali 0660 root:video.
# Dovezile (proba pe .122, mdev care strica un nod refacut): lucru-sesiune/pilot-26-09/hbbtv/receptor-027/progres.md.
#
# hdsatelit-jurnal (0.5.0, lotul imagine-050): jurnalul sistemului de dinainte de o oprire necurata pastrat la pornire
# (/home/root/logs/messages.cadere) si jurnalul driverului Wi-Fi rtl8188fu coborat la erori dupa incarcare; rotirea
# jurnalului (1024 KB x 4) e in busybox_%.bbappend.
#
# gstreamer1.0-plugins-bad-dash (0.5.0, lotul dash-050): elementul dashdemux, pentru canalele DVB-I si fluxurile IPTV
# in MPEG-DASH (.mpd). Pe 0.4.12 `gst-inspect-1.0 dashdemux` dadea "No such element" si niciun canal .mpd nu pornea.
# dashdemux2 (gstreamer1.0-plugins-good-adaptivedemux2, in imagine din 0.4.0) nu ajunge: servicemp3 face "playbin"
# (playbin v2, cu decodebin2), iar adaptivedemux2 refuza trecerea la READY fara parinte "streams-aware" (numai
# urisourcebin, decodebin3, playbin3). decodebin2 il scoate si trece la urmatorul element cu aceleasi caps: dashdemux
# (rangul PRIMARY, gst-plugins-bad 1.28.4, ext/dash), care nu cere asa ceva. Optiunea "dash" e deja in PACKAGECONFIG-ul
# implicit al retetei (cu libxml2, deja in imagine), deci nu e nevoie de bbappend. Aduce prin dependinte
# libgstadaptivedemux-1.0-0, libgsturidownloader-1.0-0 si libgstisoff-1.0-0; impreuna ~320 KB instalati, LGPL-2.1+.
# Dovezile si proba: lucru-sesiune/pilot-26-09/dash-050/progres.md.
#
# gstreamer1.0-plugins-bad-hls (0.5.0, lotul hls-050): elementul hlsdemux, pentru canalele DVB-I si fluxurile IPTV in
# HLS (.m3u8). Acelasi motiv ca la dash: hlsdemux2 (adaptivedemux2, rangul PRIMARY + 1) cere parinte "streams-aware" si
# decodebin2 din playbin v2 il scoate; hlsdemux clasic (rangul PRIMARY, ext/hls) nu cere asa ceva. Optiunea "hls" e deja
# in PACKAGECONFIG-ul implicit (descifrarea segmentelor AES-128 prin openssl: libcrypto3, deja in imagine), iar
# peticele pentru hlsdemux sunt deja in bbappend-ul din meta-oe-alliance; deci nici aici bbappend. Foloseste aceleasi
# biblioteci libgstadaptivedemux-1.0-0 si libgsturidownloader-1.0-0 ca dash: in plus numai libgsthls.so, ~88 KB
# instalati, LGPL-2.1+. Dovezile si proba: lucru-sesiune/pilot-26-09/hls-050/progres.md.
#
# hdsatelit-ipv6 (0.5.0, lotul strat-050): IPv6 oprit din fabrica. Scriptul rcS S40 pune disable_ipv6 = 1 (all si
# default) cand lipseste fisierul-semn /etc/hds-ipv6-pornit si 0 cand exista; clientul DHCPv6 are aceeasi poarta
# (recipes-local/odhcp6c). Semnul il pune si il scoate setarea IPv6 din enigma2.
#
# libdvbcsa (0.5.0, lotul strat-050): biblioteca algoritmului comun de cifrare DVB (CSA), GPL-2.0-or-later, sursa fixata
# in recipes-local/libdvbcsa; o va folosi programul care descifreaza mai tarziu inregistrarile, care nu e inca in
# imagine (fara /usr/bin/hds-decodare alegerea ramane ascunsa in enigma2).
RDEPENDS:${PN} = "\
    ffmpeg \
    hds-software-video \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugin-dvbmediasink \
    packagegroup-core-boot \
    packagegroup-base \
    enigma2-hdsatelit \
    hdsatelit-skin \
    hdsatelit-bootlogo \
    hdsatelit-watchdog \
    hdsatelit-netguard \
    hdsatelit-noduri \
    hdsatelit-jurnal \
    hdsatelit-ipv6 \
    hdsatelit-fonturi-tiresias \
    hdsatelit-feed \
    tuxbox-common \
    showiframe \
    aio-grab \
    bash \
    dropbear \
    openssh-sftp-server \
    vsftpd \
    python3-twisted-core \
    python3-twisted-web \
    opkg \
    procps \
    tzdata \
    wget \
    e2fsprogs-mke2fs \
    e2fsprogs-e2fsck \
    e2fsprogs-tune2fs \
    e2fsprogs-resize2fs \
    dosfstools \
    mtools \
    parted \
    util-linux-blkid \
    util-linux-sfdisk \
    partitions-by-name \
    volatile-media \
    modutils-loadscript \
    early-configure \
    rc-local \
    wireless-tools \
    wpa-supplicant \
    hdsatelit-wifi-usb \
    rt8188fu \
    firmware-rt8188fu \
    iproute2 \
    hdparm \
    ca-certificates \
    ofgwrite \
    ethtool \
    hds-ocr \
    hds-ocr-modele \
    glibc-gconv-cp1250 \
    glibc-gconv-iso8859-2 \
    glibc-gconv-iso8859-15 \
    glibc-gconv-iso8859-16 \
    glibc-gconv-utf-16 \
    gstreamer1.0-plugins-ugly-asf \
    gstreamer1.0-plugins-ugly-dvdsub \
    gstreamer1.0-plugins-bad-mpegpsdemux \
    gstreamer1.0-plugins-bad-mpegtsdemux \
    gstreamer1.0-plugins-bad-opusparse \
    gstreamer1.0-plugins-bad-videoparsersbad \
    gstreamer1.0-plugins-bad-dash \
    gstreamer1.0-plugins-bad-hls \
    gstreamer1.0-libav \
    gstreamer1.0-plugin-hds-mpegh \
    libdvdread \
    libdvdnav \
    libdreamdvd \
    libdvbcsa \
    ${HDS_PCSC_LIB} \
    fuse-exfat \
    exfatprogs \
    ntfs-3g \
    openvpn \
    ${HDS_WIREGUARD} \
    openresolv \
    hds-ceas-pornire \
    kernel-module-tun \
"
# wireguard-tools numai pe nucleele de la 3.10 in sus, ca in OE-Alliance (packagegroup-oea-feed-core): pe nucleele mai vechi
# (Dreambox DM820, DM7080, DM520: linux-dreambox 3.4) WireGuard nu e nici in nucleu, iar modulul din afara lui (wireguard-module,
# recomandat de wireguard-tools) cade la compilare ("WireGuard requires Linux >= 3.10"). Fara versiune de nucleu ramane in imagine.
HDS_WIREGUARD = "${@'' if bb.utils.vercmp_string_op(d.getVar('PREFERRED_VERSION_%s' % (d.getVar('PREFERRED_PROVIDER_virtual/kernel') or '')) or '99', '3.10', '<') else 'wireguard-tools'}"

# modulele Python mici cerute de pluginurile altor echipe (comentariul de sus, 06.11.2026)
RDEPENDS:${PN} += "python3-sqlite3 python3-xmlrpc python3-zoneinfo python3-tmdbsimple python3-backports-lzma python3-mutagen"

# TD8B: prezent din fabrica, dar poate fi dezinstalat fara a scoate grupul imaginii.
RRECOMMENDS:${PN} += "hds-navigator"
RRECOMMENDS:${PN}:remove:hdsflashmic = "hds-navigator"

# HSP1512A (15.12.2026, 0.8.2): reteaua Wi-Fi a receptorului (hostapd, dnsmasq, iw) in imagine din fabrica: omul fara
# router Wi-Fi de obicei nu are nici internet pe receptor ca s-o aduca din feed. Pe NAND mica (hdsflashmic) numai din feed.
RRECOMMENDS:${PN} += "hdsatelit-retea-wifi-receptor"
RRECOMMENDS:${PN}:remove:hdsflashmic = "hdsatelit-retea-wifi-receptor"

# ZTT2112A (21.12.2026, Eduard 21:13: „ZeroTier si Tailscale sa fie si astea in 0.8.2”): both private networks in the image, off until the
# user turns them on. ZeroTier takes 0.7-1.5 MB, so it is in the image; only the 60 MiB NAND variant gets it on the stick.
# Tailscale takes 4.5 MB (20 MB on MIPS, before the compression of UBIFS): on the receivers with little memory it comes by itself on
# the stick (HDS_COMPLETARI_AUTOMATE_STICK). Neither is on SH4 (Go has no port, and ZeroTier was never built there) nor on hdspc: the
# menu hides them there too (SystemInfo.py).
RRECOMMENDS:${PN} += "${@'hdsatelit-zerotier' if d.getVar('TARGET_ARCH') in ('arm', 'aarch64', 'mipsel') else ''}"
RRECOMMENDS:${PN}:remove:hdsnandmica = "hdsatelit-zerotier"
RRECOMMENDS:${PN} += "${@'hdsatelit-tailscale' if d.getVar('TARGET_ARCH') in ('arm', 'aarch64', 'mipsel') else ''}"
RRECOMMENDS:${PN}:remove:hdsflashmic = "hdsatelit-tailscale"

# PCP1312A 15.12: rt8188fu e driver extern pentru nucleele 4.x ale receptoarelor si nu se compileaza pe nucleul 6.18 al lui HD Satelit OS;
# acolo RTL8188FU merge prin rtl8xxxu din nucleu (retea-pc.cfg) cu firmware-ul din linux-firmware (NOTA 13:00: Wi-Fi USB ramane)
RDEPENDS:${PN}:remove:hdspc = "rt8188fu firmware-rt8188fu"
RDEPENDS:${PN}:append:hdspc = " kernel-module-rtl8xxxu kernel-module-rtw88-8821cu kernel-module-rtw88-8822bu kernel-module-rtw88-8822cu kernel-module-rtl8192cu kernel-module-mt7601u kernel-module-rt2800usb kernel-module-ath9k-htc linux-firmware-rtl8188 linux-firmware-rtl8192 linux-firmware-rtl8821 linux-firmware-rtl8822 linux-firmware-mt7601u linux-firmware-ralink linux-firmware-ath9k"

# PUB2112A (22.12.2026): what enigma2-hdsatelit already brings, asked for here too. In the update 0.8.0 -> 0.8.2 it is installed before them
# and this package is the last one. Internet lost in between: opkg follows the recommendations of a package only when it installs it, so
# the update taken up again from the menu ended without YouTube, the file manager and the other parts split from the interface, and
# without the native languages. A part the user removed behaves as before (enigma2-hdsatelit asks for the same ones at every update).
# Keep the list equal to what is split from enigma2-hdsatelit (R/PUB2112A/trecere/intrerupt.sh, n:252 ... n:275).
# Not enigma2-hdsatelit-oaweather-compat: a new image must not have it (the OAWeather plugin conflicts with it, a28bfded8f).
RRECOMMENDS:${PN} += "enigma2-hdsatelit-youtube enigma2-plugin-extensions-hdsfisiere \
    enigma2-plugin-extensions-hdscutlisteditor enigma2-plugin-extensions-mediascanner enigma2-plugin-systemplugins-diseqctester \
    hds-reparatie-restaurare"
RRECOMMENDS:${PN} += "${@'' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else 'hdsatelit-limbi-mari'}"
