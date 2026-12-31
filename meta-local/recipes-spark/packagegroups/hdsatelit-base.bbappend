# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark: SH4, musl, nucleul 2.6.32 binar, 141 MiB RAM,
# radacina JFFS2 de 119 MiB). Regula: nimic scos fara motiv dovedit; aici numai ce nu se poate construi sau nu are sens pe
# placa asta, fiecare cu dovada. Restul ramane si se vede la constructie (C.5) si la masuratori (C.4).
#
# 1. glibc-gconv-cp1250, -iso8859-2/15/16, -utf-16: imaginea e pe musl, nu pe glibc; conversiile acestea sunt in iconv-ul din
#    libc-ul musl (src/locale/codepages.h: iso-8859-1..16, cp1250..1258, utf-16), deci functia ramane, fara pachete
#    (ca la DM800HD, recipes-dm800).
# 2. rt8188fu, firmware-rt8188fu: modul de nucleu din afara arborelui, cere nucleu 4.x (comentariul din hdsatelit-base.bbappend)
#    si sursa nucleului; nucleul spark e binar (2.6.32.81_stm24_0217, fara sursa compilata la noi). Wi-Fi pe USB ramane prin
#    modulele binare din imaginea de pe receptorul testerului (SPK0512C, copia: kernel/drivers/net/wireless/mt7601Usta.ko si rt5370sta.ko,
#    driverele producatorului, cu firmware-ul inauntru; citesc /etc/Wireless/MT7601U/MT7601U.dat si
#    /etc/Wireless/RT2870STA/RT2870STA.dat, cerute testerului). mt7601u.bin si rt2870.bin din /lib/firmware sunt pentru
#    driverele din nucleele noi; nucleul 2.6.32 de pe placa nu are rt2800usb/mt7601u, deci nu le foloseste.
# 3. hds-navigator (WPE WebKit) nu intra in imagine, ca pe NAND-ul de 256 MB (hdsflashmic): radacina spark are 119 MiB
#    (/proc/mtd al testerului: mtd6 0x07700000), iar navigatorul cu ICU, libsoup, epoxy si fonturile e cel mai mare pachet al
#    imaginii (marimea: lucru-sesiune/pilot-26-09/hbbtv/n1-n2/progres.md). Memoria: Linux vede 141 MiB, cu 62 MiB liberi sub
#    imaginea de pe receptorul testerului, pe Python 2.7 (DATE-WLAD.md); WPE sub qemu a avut pana la 344 MB VmRSS (margine de sus, STADIU-NVM.md).
#    Ramane functie in feed daca WPE se construieste pentru sh4 (neprobat: JavaScriptCore fara JIT pe SH4, CLoop).
# Kodi nu e in hdsatelit-base, deci nu e nimic de scos. WireGuard iese singur: HDS_WIREGUARD da gol sub nucleul 3.10
# (PREFERRED_VERSION_linux-spark-bin din spark.conf), cum e scris in hdsatelit-base.bb.
# 4. hdsatelit-bluetooth-usb (SPK0712A, 07.12.2026): cere cu RDEPENDS kernel-module-btusb, -hidp, -uhid si -hid-generic, iar
#    nucleul binar spark NU are Bluetooth deloc: modules.builtin al receptorului testerului (135 de module, lista in
#    recipes-spark/linux/linux-spark-bin-module-in-nucleu.inc) si cele 44 de .ko ale lui n-au nimic din bluetooth/btusb/hci/
#    hidp/l2cap/rfcomm, iar in uImage nu e niciun sir "Bluetooth"; uhid (3.6) si hid-generic (3.5) nici nu exista in 2.6.32.
#    Fara pachetele acestea pachetul nu se poate instala (RDEPENDS tari), iar regula udev a lui (tastaturi Bluetooth) n-ar
#    avea ce prinde (si oricum pe spark nu e udev: VIRTUAL-RUNTIME_dev_manager = busybox-mdev). Pe celelalte masini ramane. Se pune la loc daca apare un nucleu spark cu Bluetooth (CONFIG_BT).
# 5. RST0812A (08.12.2026), marimea radacinii JFFS2 (136 MiB fata de pragul de 104, coada 08.12 18:56), ce nu foloseste nimic pe placa:
#    - openssl3-compat (libssl3, libcrypto3; ~2,3 MiB): e pentru modulele altora compilate pe OpenSSL 3 pentru ARM/MIPS (OSCam-ul
#      lui Levi45); pentru SH4 nu exista asemenea binare, iar programele imaginii folosesc OpenSSL 4;
#    - python3-mutagen (~0,4 MiB): numai pentru pluginurile altora (codul imaginii nu-l importa); un plugin care il cere il aduce
#      din feed.
# 6. RST0812A (08.12.2026), runda 2 a marimii (114 MiB dupa runda 1):
#    - ofgwrite (~1,8 MiB, cel mai mare program din imagine): pe spark nu are ce scrie. Instalarea imaginii din mers
#      (Components/HdsImagineOnline.py) cauta in arhiva kernel.bin + rootfs.tar.bz2, iar imaginea spark e uImage + e2jffs2.img
#      (enigma2/, scrisa de incarcatorul placii de pe stick); ofgwrite nu scrie radacini JFFS2 pe NAND (numai UBI si eMMC).
#      Fara /usr/bin/ofgwrite ramura aceea nu porneste; copia imaginii (HdsCopieImagine) nu-l foloseste;
#    - gstreamer1.0-plugin-hds-mpegh (decodorul MPEG-H 3D Audio, ~0,35 MiB cu libmpeghdec): MPEG-H se emite numai in
#      Coreea de Sud si in Brazilia (TV 3.0), nu pe satelitii europeni, si nu s-ar decoda in timp real pe SH4 la 450 MHz.
RDEPENDS:${PN}:remove:spark = "glibc-gconv-cp1250 glibc-gconv-iso8859-15 glibc-gconv-iso8859-16 glibc-gconv-iso8859-2 glibc-gconv-utf-16 rt8188fu firmware-rt8188fu hdsatelit-bluetooth-usb openssl3-compat python3-mutagen ofgwrite gstreamer1.0-plugin-hds-mpegh"
RRECOMMENDS:${PN}:remove:spark = "hds-navigator"
PR:append:spark = ".spark3"
