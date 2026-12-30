SUMMARY = "Imaginea HDSatelit"
DESCRIPTION = "enigma2 HDSatelit pe baza OE-Alliance. Monea Software pentru HD Satelit."
LICENSE = "MIT"
# versiunea se tine dupa configure.ac din depozitul imaginii (AC_INIT) si dupa DISTRO_VERSION din hdsatelit.conf
PV = "0.8.2"

# hdsatelit-nume-local: numele hdsatelit.local in reteaua de acasa (avahi-publish), pe langa numele receptorului
# Captura USB: arecord este in pachetul aplay inclusiv pe MIPS.
IMAGE_INSTALL:append = " alsa-utils-aplay"
EXTRA_IMAGEDEPENDS:append = " ${@'hds-whisper hds-whisper-model' if d.getVar('TARGET_ARCH') in ('aarch64', 'x86_64') or 'neon' in (d.getVar('TUNE_FEATURES') or '').split() else ''}"
IMAGE_INSTALL = "hdsatelit-base hdsatelit-ssh hdsatelit-nume-local"
# LRS0912A: catalogurile ro si en ale receptoarelor cu memorie mica (inainte erau RDEPENDS ale enigma2-hdsatelit)
IMAGE_INSTALL:append = " hdsatelit-skin-2k"
IMAGE_INSTALL:append:hdsflashmic = " enigma2-hdsatelit-po-ro enigma2-hdsatelit-po-en"

# Tunerul Xbox trebuie sa porneasca fara o instalare manuala dupa prima pornire.
# Pachetul gol sau o recomandare pierduta nu sunt dovada ca driverul e in rootfs.
ROOTFS_POSTPROCESS_COMMAND += "hds_verifica_tunere_usb "
python hds_verifica_tunere_usb() {
    import pathlib
    if d.getVar('HDS_XBOX_DISPONIBIL') != '1':
        return
    root = pathlib.Path(d.getVar('IMAGE_ROOTFS'))
    modules = ['dvb-usb-dib0700', 'mn88472', 'dvb-usb-dvbsky',
               'dib0070', 'dib0090', 'dib3000mc', 'dib7000m', 'dib7000p', 'dibx000_common']
    if d.getVar('MACHINE') in d.getVar('HDS_XBOX_TDA_MODUL').split():
        modules.append('tda18250')
    missing = [name + '.ko' for name in modules if not list((root / 'lib/modules').glob('**/' + name + '.ko*'))]
    missing += [name for name in ('dvb-usb-dib0700-1.20.fw', 'dvb-demod-mn88472-02.fw')
                if not (root / 'lib/firmware' / name).is_file()]
    if missing:
        bb.fatal('Xbox USB: lipsesc din imagine: ' + ', '.join(missing))
}
# Completarile in imagine (0.7.5, HDS_COMPLETARI_IN_IMAGINE si HDS_COMPLETARI_PACHETE din conf/distro/hdsatelit.conf; Eduard
# 13.11.2026 11:44): limbile din feed, recunoasterea textului si driverele USB din feed, pe masinile unde incap
def hds_completari_in_imagine(d):
    if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':'):
        return ''
    if d.getVar('HDS_COMPLETARI_IN_IMAGINE') != '1':
        return ''
    pachete = (d.getVar('HDS_COMPLETARI_PACHETE') or '').split()
    # Keep the optional OCR service out of MIPS root filesystems.
    if (d.getVar('TARGET_ARCH') or '').startswith('mips'):
        pachete = [p for p in pachete if not p.startswith('hds-ocr')]
    return (' ' + ' '.join(pachete)) if pachete else ''
IMAGE_INSTALL:append = "${@hds_completari_in_imagine(d)}"
# MIPS omits hds-ocr from the root filesystem. Build the two OCR packages
# for the feed so subtitle plugins can use Leptonica's PNG and JPEG support.
do_rootfs[depends] += "${@'tesseract:do_package_write_ipk leptonica:do_package_write_ipk' if (d.getVar('TARGET_ARCH') or '').startswith('mips') else ''}"

# Build the driver IPKs alongside small NAND images, without installing them in flash.
# The signed offline subset is added to the installation media during packaging.
do_build[depends] += "${@'hdsatelit-drivere-feed:do_build' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') and d.getVar('MACHINE') in ('vusolo2', 'vuzero', 'vusolose') else ''}"
# LMB1: numai modelele cu flash mic au mai putine limbi. Pe cele mari continutul
# ramane acelasi, dar si nativele au pachete proprii, dezinstalabile separat.
IMAGE_INSTALL:append = "${@' ' + ' '.join('enigma2-hdsatelit-po-' + l for l in (d.getVar('HDS_LIMBI_NATIVE') or '').split()) if 'hdsflashmic' not in (d.getVar('OVERRIDES') or '').split(':') else ''}"
# VAL2712A (27.12.2026): the packages that an image asks from its feed for the stick (HDS_COMPLETARI_AUTOMATE_STICK) and that its own build did not make: the feed takes the packages of
# a model from its own build (poarta_feed_intreg.py). Beside the image, nothing of them goes in the flash. The Vu+ with a small memory, and the STi7111 receivers with the system in NAND.
HDS_LANGA_IMAGINE_TOATE = "hds-calibration-assets hdsatelit-ajutor hdsatelit-cauta-dictionar"
HDS_LANGA_IMAGINE_VUPLUS = "${HDS_LANGA_IMAGINE_TOATE} hds-navigator wpewebkit ttf-dejavu libepoxy libxkbcommon libxslt woff2 brotli"
def hds_langa_imagine_stick(d):
    masina = d.getVar('MACHINE')
    if masina in ('vusolo', 'vusolo2', 'vuzero', 'vusolose') and 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':'):
        r = d.getVar('HDS_LANGA_IMAGINE_VUPLUS')
    elif masina in ('spark', 'spark7162'):
        r = d.getVar('HDS_LANGA_IMAGINE_TOATE')
    else:
        return ''
    return ' '.join(x + ':do_package_write_ipk' for x in r.split())
do_build[depends] += "${@hds_langa_imagine_stick(d)}"

# fara arhiva de localizari si fara limbi in plus: interfata are traducerile ei in enigma2-hdsatelit
IMAGE_LINGUAS = ""
IMAGE_LOCALES_ARCHIVE = ""

# Accesul SSH: root intra numai cu o cheie din /home/root/.ssh/authorized_keys sau cu parola receptorului (pachetul
# hdsatelit-ssh: la prima pornire o parola la intamplare, apoi cea aleasa de om in Setari > Retea > Parola receptorului),
# cu parola numai din reteaua de acasa; fara parola se intra numai prin optiunea „Fără parolă în rețeaua locală”
# (pam_access pe adresa clientului, dropbear_%.bbappend din acest strat), oprita implicit.
# Accesul FTP (vsftpd din hdsatelit-base, recipes-local/vsftpd): portul 21, root cu aceeasi parola, numai din reteaua de
# acasa, fara anonim.
# Trasaturile allow-empty-password, empty-root-password si allow-root-login lipsesc dinadins: fara empty-root-password,
# rootfs-postcommands pune `root:*:` (nicio parola pana la prima pornire); fara allow-empty-password dropbear nu
# primeste -B (logarea fara nicio dovada, prin metoda „none”); allow-root-login ar scoate numai un -w pe care
# /etc/default/dropbear din bbappend-ul OE-Alliance nu il are.
IMAGE_FEATURES += "package-management"

# busybox-telnetd si busybox-inetd vin ca RRECOMMENDS ale lui busybox (bbappend-ul OE-Alliance) si ar porni telnet
# (portul 23, fara parola) si inetd; recomandarile se refuza aici, iar paza de mai jos opreste constructia daca intra
# totusi pe alta cale.
BAD_RECOMMENDATIONS += "busybox-telnetd busybox-inetd"

# VPN si exFAT (hdsatelit-base): recomandarile care nu intra. wireguard-tools recomanda modulul WireGuard din afara
# nucleului (nucleul il are deja) si suportul DNS openresolv; libfuse2 recomanda utilitarele FUSE,
# intre ele fusermount cu setuid (montarea exFAT se face ca root, prin mount.exfat-fuse).
# BAD_RECOMMENDATIONS se potriveste numai pe numele adevarat al pachetului, nu pe ce ofera el (Provides): modulul
# WireGuard din afara nucleului e in pachetul kernel-module-wireguard-4.4.35 (Provides: kernel-module-wireguard), deci
# numele cu versiunea nucleului il tine afara (nucleul 4.4.35 are WireGuard inauntru: modules.builtin are
# kernel/net/wireguard/wireguard.ko).
BAD_RECOMMENDATIONS += "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module fuse-utils libulockmgr"
# Primul Amiko Viper 4K (V10, masina viper4k, lotul imagine-060-v10): nucleul lui (linux-amiko 4.4.35, defconfig
# viper4k) NU are WireGuard inauntru (fara CONFIG_WIREGUARD; V20 il are =y), deci acolo modulul din afara nucleului
# (wireguard-module, pachetul kernel-module-wireguard, recomandat de wireguard-tools prin bbappend-ul OE-Alliance) intra
# in imagine, iar ecranul VPN il gaseste sub /lib/modules (Components/HdsVpn.py, de la 0.6.3). openresolv intra pe toate modelele.
# Numai pe viper4k: pe celelalte masini lista de mai sus ramane neschimbata.
BAD_RECOMMENDATIONS:remove:viper4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Octagon SF8008 (masina sf8008, lotul imagine-060-sf8008): nucleul lui (linux-octagon 4.4.35, defconfig sf8008) NU are
# nici el WireGuard inauntru, deci modulul din afara nucleului intra si aici, ca pe viper4k.
# oem-info (recomandat de masina prin MACHINE_EXTRA_RRECOMMENDS, trasatura oem-info din sf8008.conf) rescrie la fiecare
# pornire /usr/lib/enigma.info dupa /proc/stb/info/type; imaginea noastra nu are acel fisier (numele vin din
# /etc/hdsatelit-model), iar scriptul l-ar face din nou, numai cu un rand checksum=. Nu intra.
BAD_RECOMMENDATIONS:remove:sf8008 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:append:sf8008 = " oem-info"
# Uclan Ustym 4K PRO (masina ustym4kpro, lotul ustym4kpro): geamanul lui SF8008 (stratul meta-uclan e o copie a lui
# meta-octagon); nucleul lui (linux-uclan 4.4.35, defconfig ustym4kpro) NU are nici el WireGuard inauntru, iar masina are
# si ea trasatura oem-info (ustym4kpro.conf), deci aceleasi doua randuri ca pe sf8008.
BAD_RECOMMENDATIONS:remove:ustym4kpro = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:append:ustym4kpro = " oem-info"
# Uclan Ustym 4K S2 OTT X (machine ustym4ks2ottx, MDD1912B 19.12.2026; linux-uclan 4.4.176, defconfig ustym4ks2ottx): no
# CONFIG_WIREGUARD in the defconfig, so the out-of-tree module goes in, as on sx88v2. The machine has no oem-info feature
# (ustym4ks2ottx.conf), so oem-info is not recommended and needs no BAD_RECOMMENDATIONS row.
BAD_RECOMMENDATIONS:remove:ustym4ks2ottx = "kernel-module-wireguard kernel-module-wireguard-4.4.176 wireguard-module"
# Octagon SF8008 MINI 4K (masina sf8008m, lotul imagine-060-sf8008m): nucleul lui (linux-octagon 4.4.35, defconfig
# sf8008m) NU are nici el WireGuard inauntru, deci modulul din afara nucleului intra si aici, ca pe sf8008. oem-info nu
# e recomandat pe sf8008m (masina nu are trasatura oem-info, iar reteta lui e numai pentru sf8008, sfx6008 si sx88v2),
# deci nu e nevoie de el in BAD_RECOMMENDATIONS; verifica-pachete-060.sh il cere oricum lipsa din manifest.
BAD_RECOMMENDATIONS:remove:sf8008m = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Octagon SX88V2 4K DUAL OS si SX988 4K DUAL OS (V19, 14.11.2026; masinile sx88v2 si sx988, nucleul linux-octagon 4.4.176):
# defconfig-urile lor NU au WireGuard inauntru (fara CONFIG_WIREGUARD), deci modulul din afara nucleului intra, ca pe
# sf8008. oem-info: sx88v2 are trasatura oem-info (sx88v2.conf, reteta oem-info il are), deci afara ca pe sf8008; sx988 n-o
# are (nu e recomandat).
BAD_RECOMMENDATIONS:remove:sx88v2 = "kernel-module-wireguard kernel-module-wireguard-4.4.176 wireguard-module"
BAD_RECOMMENDATIONS:append:sx88v2 = " oem-info"
BAD_RECOMMENDATIONS:remove:sx988 = "kernel-module-wireguard kernel-module-wireguard-4.4.176 wireguard-module"
# Qviart OG 2S 4K (OGS1712A, 17.12.2026; machine og2s4k, kernel linux-qviart 4.4.176): its defconfig is the same as
# the sx88v2 one (no CONFIG_WIREGUARD), so the out-of-tree module goes in, as on the SF8008. The machine has no oem-info
# feature (og2s4k.conf), so oem-info is not recommended there.
BAD_RECOMMENDATIONS:remove:og2s4k = "kernel-module-wireguard kernel-module-wireguard-4.4.176 wireguard-module"
# og2s4k.conf recommends firmware-uwe5621 (MACHINE_EXTRA_RRECOMMENDS), but no UWE5621 driver exists for this board: none in
# og2s4k-hiko-20230804 and none in modules.builtin of the public OE-Alliance image of the machine (16.12.2026). The firmware
# alone does nothing, and as a LicenseRef-Proprietary package it would need a vendor catalog entry; it stays out.
BAD_RECOMMENDATIONS:append:og2s4k = " firmware-uwe5621"
# Otex Spider X 4K (SPX1912A, 19.12.2026): MACHINEBUILD spiderx4k on the machine sx88v2 (the rows :sx88v2 above apply too,
# MACHINEBUILD is in MACHINEOVERRIDES through octagon-hisi.inc); its GX1133 satellite tuner comes from hds-spiderx4k-tuner.
IMAGE_INSTALL:append:spiderx4k = " hds-spiderx4k-tuner"
# Icone Iron Plus (ICP2012A, 20.12.2026): MACHINEBUILD ironplus on the machine sf8008 (the rows :sf8008 apply too,
# MACHINEBUILD is in MACHINEOVERRIDES through octagon-hisi.inc); its Icone remote comes from hds-ironplus-rc.
IMAGE_INSTALL:append:ironplus = " hds-ironplus-rc"
# GigaBlue UHD TRIO 4K (masina gbmv200, MACHINEBUILD gbtrio4k, lotul modele-noi-0611): nucleul lui (linux-gigablue
# 4.4.35, defconfig gbmv200) NU are nici el WireGuard inauntru, deci modulul din afara nucleului intra si aici, ca pe
# sf8008. oem-info nu e recomandat (masina nu are trasatura oem-info: gbmv200.conf, gigablue-mv200.inc).
BAD_RECOMMENDATIONS:remove:gbtrio4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# GigaBlue UHD TRIO 4K PRO (gbtrio4kpro, aceeasi masina gbmv200 si acelasi nucleu, GBT0112A): la fel.
BAD_RECOMMENDATIONS:remove:gbtrio4kpro = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Tot GigaBlue TRIO 4K: clasa GigaBlue face ext4-ul radacinii de marime fixa (gigablue-mv200.inc: IMAGE_ROOTFS_SIZE ?=
# "624288" KB). 0.7.1 incapea la limita, 0.7.2 nu mai incapea (mkfs.ext4: Could not allocate block); partitia userdata are
# 7000M, deci 768 MiB e in siguranta. Pana la 0.7.4 valoarea statea numai in local.conf-ul dosarului de constructie
# (fa-dosar-build-60.sh, 9e70ee19f); aici e in strat, deci intra la orice dosar gbtrio4k (overridul vine din
# MACHINEOVERRIDES =. MACHINEBUILD, gigablue-oem.inc). Proba la constructie: bitbake -e hdsatelit-image | grep ^IMAGE_ROOTFS_SIZE=
IMAGE_ROOTFS_SIZE:gbtrio4k = "1048576"
# GigaBlue UHD TRIO 4K PRO: same gigablue-mv200.inc class and same 7000M userdata partition (emmc_partitions.xml
# identical to the Trio one in gbtrio4kpro-partitions-20230110), so the same size as Trio (GBT0112A; MDB1912B:
# Trio's 1 GiB of 0.8.1).
IMAGE_ROOTFS_SIZE:gbtrio4kpro = "1048576"
# Wi-Fi si Bluetooth intern UNISOC UWE5621 (numai Pro): modulele vin in gigablue-dvb-modules-gbtrio4kpro si le incarca
# `load` (uwe5621_bsp_sdio.ko, uwe5621_wifi.ko, sprdbt_tty.ko); firmware-ul (wcnmodem.bin, uwewifi/*.ini, bt_*.ini),
# hciattach_sprd (pornit la boot pe /dev/ttyBT0) si tabela tastelor telecomenzii Bluetooth sunt numai RECOMANDATE de
# masina (gigablue-oem.inc, randul gbtrio4kpro); le cerem aici, ca pe Quad 4K Pro, plus bluez5 pentru imperecherea
# din imagine. In reteta imaginii, nu in hdsatelit-base: pachetele _gbmv200 raman aceleasi la Trio si Pro, iar feedul
# e comun pe arhitectura (GBT0112A).
IMAGE_INSTALL:append:gbtrio4kpro = " firmware-uwe5621 gigablue-hciattach-${MACHINE} gigablue-bluetooth-keymaps bluez5"
# Receptoarele Broadcom (06.11.2026, lotul vuplus4k): Vu+ Solo 4K (linux-vuplus 3.14.28), Uno 4K SE (4.1.20), Duo 4K
# (4.1.45) si AX HD51 (masina hd51, linux-gfutures 4.10.12). Niciun defconfig nu are CONFIG_WIREGUARD (grep pe
# recipes-linux/linux-vuplus-*/<masina>/defconfig si linux-gfutures-4.10.12/hd51/defconfig, OE-Alliance 6.0), deci modulul
# din afara nucleului intra, ca pe viper4k; CONFIG_TUN=m pe toate, deci kernel-module-tun ramane.
BAD_RECOMMENDATIONS:remove:vusolo4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:vuuno4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:vuultimo4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:vuuno4kse = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:vuzero4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:vuduo4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:vuduo4kse = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Vu+ Duo 4K Lite (VU1): nucleul linux-vuplus 4.1.20 al lui (meta-vuplusde, defconfig_initrd) nu are nici el
# CONFIG_WIREGUARD; CONFIG_TUN=m
BAD_RECOMMENDATIONS:remove:vuduo4klite = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# GigaBlue UHD Quad 4K Pro (ALFA, 12.11.2026): nucleul linux-gigablue 4.1.20 (sursa "pro", defconfig_initrd gb7252) nu are
# CONFIG_WIREGUARD; CONFIG_TUN=m
BAD_RECOMMENDATIONS:remove:gbquad4kpro = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# GigaBlue UHD X3 4K (MGX, 12.11.2026): nucleul linux-gigablue 4.1.20 (gb72604/defconfig) nu are CONFIG_WIREGUARD;
# CONFIG_TUN=m
BAD_RECOMMENDATIONS:remove:gbx34k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:hd51 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Axas E4HD Ultra 4K (MDA1912B, 19.12.2026; machine 8100s, linux-ceryon 4.10.12): the 8100s defconfig has no
# CONFIG_WIREGUARD either, so the out-of-tree module goes in, like on hd51; CONFIG_TUN=m
BAD_RECOMMENDATIONS:remove:e4hdultra = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Zgemma H17 COMBO (MH7, 12.11.2026; masina h17, meta-airdigital, linux-airdigital 4.10.12): defconfig-ul h17 nu are
# CONFIG_WIREGUARD; CONFIG_TUN=m. Clasa imaginii masinii (airdigital-emmc_image_multiboot16gb.bbclass) face ext4-ul radacinii
# de marime fixa IMAGE_ROOTFS_SIZE (589824 KB in airdigital-arm.inc) si il pune in disk.img-ul de 1 GiB, in userdata (p12,
# 684015 KiB in imaginea publica). Radacina Duo 4K 0.7.4 are 390 MiB de fisiere (-i 4096: ~36 MiB tabele de inoduri, plus
# jurnalul): 640 MiB lasa loc si incape tot in userdata-ul din disk.img. Arhiva de stick are rootfs.tar.bz2, nu ext4-ul.
BAD_RECOMMENDATIONS:remove:h17 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# ZHS0512A (05.12.2026): A5 (radacina ~569 MiB, ca H7) nu mai incape cu 5% rezerva in ext4-ul de 640 MiB, iar ext4-ul nu poate
# creste singur: clasa pune userdata la capatul unui disk.img de EMMC_IMAGE_SIZE (1048576 KiB = 1 GiB, deci userdata de
# 684015 KiB), iar un ext4 mai mare ar trece peste tabela GPT de rezerva de la capat. Pe receptor toate cele 8 locuri
# (STARTUP root=/dev/mmcblk0p12 rootsubdir=linuxrootfsN) stau in userdata p12, pe eMMC-ul de 16 GB, deci marim disk.img-ul
# de recuperare (nepublicat) si ext4-ul impreuna: 1 MiB + boot 3 + rescue 32 + 8 nuclee x 8 + swap 256 = 356 MiB inaintea
# lui userdata, plus 1024 MiB ext4, plus 1 MiB pentru GPT-ul de rezerva = 1381 MiB. resizerootfs nu intra (hds-zgemma-h17.inc),
# deci ext4-ul ramane cat userdata-ul din disk.img. _multi.zip are rootfs.tar.bz2 si nu se schimba. Proba: R/ZHS0512A,
# test_zhs0512a_h17_loc_080 (disk.img facut pe PC cu comenzile clasei: valid, sgdisk -v fara probleme).
IMAGE_ROOTFS_SIZE:h17 = "1048576"
EMMC_IMAGE_SIZE:h17 = "1414144"
# Edision OS mio+ 4K, OS mio 4K, OS mini 4K (VAL2412A, 26.12.2026): edision-arm.inc has IMAGE_OVERHEAD_FACTOR 1.0, so the ext4 of the recovery image was as
# big as the files and mkfs.ext4 found no block for the last ones (0.8.2). 1 GiB, as above; the root partition has 1726 MiB (osmio4k-emmcimg.bbclass).
IMAGE_ROOTFS_SIZE:osmio4kplus = "1048576"
IMAGE_ROOTFS_SIZE:osmio4k = "1048576"
IMAGE_ROOTFS_SIZE:osmini4k = "1048576"
# Dreambox DM900 si DM920 (MDM dm900 wireguard, 12.11.2026; meta-dream, linux-dreambox 3.14-1.17): defconfig-urile
# dm900 si dm920 nu au CONFIG_WIREGUARD, deci modulul din afara nucleului intra (wireguard-linux-compat merge de la 3.10);
# CONFIG_TUN=m, deci kernel-module-tun ramane.
BAD_RECOMMENDATIONS:remove:dm900 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:dm920 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# Zgemma H9 COMBO si H9 TWIN (MH9, 12.11.2026; masina h9combo, meta-airdigital): nucleul linux-airdigital 4.4.35 (defconfig
# h9combo) nu are CONFIG_WIREGUARD; CONFIG_TUN=m. Clasa imaginii masinii (airdigital-fastboot8gb_image.bbclass) face
# ext4-ul radacinii de marime fixa, IMAGE_ROOTFS_SIZE = 460800 KB (450 MiB), iar radacina 0.7.4 are ~462 MiB (SF8008
# 0.7.4, 12.11.2026): ca pe GigaBlue TRIO 4K, 768 MiB (partitia userdata are cateva GB). Numai ext4-ul din deploy; arhiva
# de stick are rootfs.tar.bz2.
BAD_RECOMMENDATIONS:remove:h9combo = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
IMAGE_ROOTFS_SIZE:h9combo = "1048576"
# Novaler Multibox 4K PRO (MNP, 12.11.2026; masina multiboxpro, meta-maxytec): maxytec-hisil-3798mv200.inc si multiboxpro.conf
# pun MTD_ROOTFS = "mmcblk0p20", dar in tabela producatorului (bootargs-8gb.bin) p20 e linuxkernel2, iar pornirea
# (maxytec-fastboot8gb_image.bbclass, STARTUP) e root=/dev/mmcblk0p23 rootsubdir=linuxrootfs1 kernel=/dev/mmcblk0p19.
# hds_reguli_model compara MTD_ROOTFS cu rootfs_part= din reguli; garda din imagine citeste /proc/cmdline (p23). Deci aici
# valoarea adevarata. Nucleul linux-maxytec 4.4.35 (defconfig multiboxpro) are CONFIG_WIREGUARD=y (in nucleu, ca pe V20) si
# CONFIG_TUN=m: BAD_RECOMMENDATIONS ramane cel implicit (fara modulul din afara). Clasa imaginii masinii nu fixeaza marimea
# ext4-ului radacinii (fara IMAGE_ROOTFS_SIZE, spre deosebire de H9).
MTD_ROOTFS:multiboxpro = "mmcblk0p23"
# Zgemma H9 TWIN SE si H9 COMBO SE (MHS, 12.11.2026; masina h9combose): acelasi nucleu si aceeasi clasa de imagine ca
# h9combo de mai sus (defconfig-ul h9combose e identic cu h9combo in OE-Alliance 6.0), deci aceleasi doua randuri.
BAD_RECOMMENDATIONS:remove:h9combose = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
IMAGE_ROOTFS_SIZE:h9combose = "1048576"

INHIBIT_DEFAULT_DEPS = "1"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PSEUDO_INCLUDE_PATHS .= ",${TMPDIR}/rootfs/${MACHINE}"
SSTATE_ALLOW_OVERLAP_FILES += "${DEPLOY_DIR_IMAGE}"

export IMAGE_BASENAME = "hdsatelit-image"

inherit hds-zgemma-nand
# IMG0212A: ext4-ul de recuperare HiSilicon cu -i 16384 (classes/hds-ext4-inoduri.bbclass), tot inainte de image
inherit hds-ext4-inoduri
inherit image
inherit hds-usb-image
inherit python3-dir
HDS_SMOKE_TOOL := "${THISDIR}/../../files/hds-smoke-gate.py"
inherit hds-smoke
HDS_VENDOR_TOOL := "${THISDIR}/../../files/hds-vendor-gate.py"
inherit hds-vendor
# Zgemma H7, H17 COMBO, H9 SE, H9 COMBO, H9 TWIN SE (ZGA0412A, 04.12.2026): ce tine numai de masina (pachetele inchise ale
# portii vendor de mai jos, paza pornirii, locul arhivei) sta in recipes-local/images/hds-zgemma-<masina>.inc; pe celelalte
# masini fisierul nu exista si include nu face nimic. Randul sta aici, nu langa HDS_VENDOR_PACHETE_INCHISE, ca ramurile
# celorlalte modele (care adauga acolo) sa se uneasca fara conflict.
include recipes-local/images/hds-zgemma-${MACHINE}.inc
# Poarta vendor pe model (PRT0212B, 03.12.2026). Catalogul aprobat e files/hds-vendor/<MACHINEBUILD>.json, scris de
# receptor/imagine-hdsatelit/oe-build/fa-catalog-vendor.py NUMAI din arhivele fixate in retete (DL_DIR, stratul OE-Alliance) si
# din schimbarile retetelor refacute pe ele, niciodata din radacina verificata; se revizuieste si se comite ca orice cod.
# HDS_VENDOR_PACHETE_INCHISE[<MACHINEBUILD>] = pachetele inchise ale modelului, toate cu inventar in catalog (unealta opreste
# daca pkgdata are un pachet inchis necatalogat si neexclus). Un model fara rand aici nu are catalog aprobat: ambele variabile
# raman goale si poarta opreste imaginea lui intreaga (fara aprobare implicita). Faza 2 (03.12): Dinobot, sf8008m, Dreambox,
# GigaBlue Quad 4K Pro si Vu+; unde A5 aduce firmware-mn8847x prin hdsatelit-tunere-usb, versiunea lui (pachet allarch) e luata din
# alta imagine A5 pana la prima imagine A5 a cheii (version_source in catalog), iar poarta si --acoperire o verifica pe constructia
# cheii.
HDS_VENDOR_DIR := "${THISDIR}/../../files/hds-vendor"
HDS_VENDOR_PACHETE_INCHISE[sf8008] = "firmware-mn8847x octagon-dvb-modules-sf8008 octagon-hihalt-hisi3798mv200 octagon-libs-sf8008 octagon-opengl-hisi3798mv200 octagon-partitions-sf8008 octagon-reader-sf8008 octagon-showiframe-hisi3798mv200 octagon-tntfs-3798mv200"
HDS_VENDOR_PACHETE_INCHISE[ustym4kpro] = "firmware-mn8847x uclan-dvb-modules-ustym4kpro uclan-hihalt-hisi3798mv200 uclan-libs-ustym4kpro uclan-opengl-hisi3798mv200 uclan-partitions-ustym4kpro uclan-reader-ustym4kpro uclan-showiframe-hisi3798mv200 uclan-tntfs-3798mv200"
# Uclan Ustym 4K S2 OTT X (MDD1912B): no firmware-mn8847x (the defconfig has no MEDIA_TUNER_TDA18250, so the machine is not in
# HDS_XBOX_MASINI); firmware-uwe5621 is recommended by uclan-hisi.inc and asked for by hdsatelit-base.bbappend (as on sx88v2).
HDS_VENDOR_PACHETE_INCHISE[ustym4ks2ottx] = "firmware-uwe5621 uclan-dvb-modules-ustym4ks2ottx uclan-hihalt-hisi3798mv300 uclan-libs-ustym4ks2ottx uclan-opengl-hisi3798mv300 uclan-partitions-ustym4ks2ottx uclan-reader-ustym4ks2ottx uclan-showiframe-hisi3798mv300 uclan-tntfs-3798mv300"
HDS_VENDOR_PACHETE_INCHISE[viper4k] = "amiko-dvb-modules-viper4k amiko-hihalt-viper4k amiko-libs-viper4k amiko-opengl-viper4k amiko-partitions-viper4k amiko-reader-viper4k amiko-showiframe-viper4k amiko-tntfs-3798mv200 firmware-mn8847x"
HDS_VENDOR_PACHETE_INCHISE[gbtrio4k] = "firmware-mn8847x gigablue-dvb-modules-gbtrio4k gigablue-hihalt-gbmv200 gigablue-libs-gbmv200 gigablue-opengl-gbmv200 gigablue-partitions-gbtrio4k gigablue-reader-gbtrio4k gigablue-showiframe-gbmv200 gigablue-tntfs-3798mv200"
# GigaBlue UHD TRIO 4K PRO (MDB1912B): the Trio packages with the Pro archives, plus the closed Wi-Fi/Bluetooth pieces of
# the board (firmware-uwe5621, gigablue-hciattach-gbmv200), which IMAGE_INSTALL:append:gbtrio4kpro pulls in.
HDS_VENDOR_PACHETE_INCHISE[gbtrio4kpro] = "firmware-mn8847x firmware-uwe5621 gigablue-dvb-modules-gbtrio4kpro gigablue-hciattach-gbmv200 gigablue-hihalt-gbmv200 gigablue-libs-gbmv200 gigablue-opengl-gbmv200 gigablue-partitions-gbtrio4kpro gigablue-reader-gbtrio4kpro gigablue-showiframe-gbmv200 gigablue-tntfs-3798mv200"
# Edision OS mio+ 4K, OS mio 4K, OS mini 4K (MDB1912B; catalogs from the pinned sources, hds-vendor-spec/edision.py):
# board drivers, the V3D EGL/GLES libraries, the Availink demodulator firmware, the Xbox One tuner firmware and, on the
# two mio, the internal QCA6174 Wi-Fi/Bluetooth firmware.
HDS_VENDOR_PACHETE_INCHISE[osmio4kplus] = "edision-dvb-modules-osmio4kplus edision-libv3d firmware-mn8847x firmware-qca6174 linux-firmware-dvb-fe-avl62x1 linux-firmware-dvb-fe-avl68x2"
HDS_VENDOR_PACHETE_INCHISE[osmio4k] = "edision-dvb-modules-osmio4k edision-libv3d firmware-mn8847x firmware-qca6174 linux-firmware-dvb-fe-avl62x1 linux-firmware-dvb-fe-avl68x2"
HDS_VENDOR_PACHETE_INCHISE[osmini4k] = "edision-dvb-modules-osmini4k edision-libv3d firmware-mn8847x linux-firmware-dvb-fe-avl62x1 linux-firmware-dvb-fe-avl68x2"
HDS_VENDOR_PACHETE_INCHISE[ax51] = "firmware-mn8847x gfutures-dvb-modules-hd51 hd-v3ddriver-hd51"
# WWIO BRE2ZE 4K (BRZ2012A): same board as AX HD51, its own driver archive (MACHINE_DRIVER bre2ze4k), same EGL and
# tuner firmware; source reference catalog (hds-vendor-spec/ax.py), checked by the first build with --acoperire
HDS_VENDOR_PACHETE_INCHISE[bre2ze4k] = "firmware-mn8847x gfutures-dvb-modules-bre2ze4k hd-v3ddriver-hd51"
# Axas E4HD Ultra 4K (MDA1912B, 19.12.2026): source reference (pregateste-vendor-surse.py, hds-vendor-spec/ceryon.py), no image
# built yet; the first build checks it with the gate and --acoperire
HDS_VENDOR_PACHETE_INCHISE[e4hdultra] = "ceryon-dvb-modules-e4hd ceryon-v3ddriver-8100s"
HDS_VENDOR_PACHETE_INCHISE[sf8008m] = "firmware-mn8847x octagon-dvb-modules-sf8008m octagon-hihalt-hisi3798mv200 octagon-libs-sf8008m octagon-opengl-hisi3798mv200 octagon-partitions-sf8008m octagon-reader-sf8008m octagon-showiframe-hisi3798mv200 octagon-tntfs-3798mv200"
HDS_VENDOR_PACHETE_INCHISE[viper4kv20] = "dinobot-dvb-modules-u57 dinobot-hihalt-u57 dinobot-libs-u57 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u57 firmware-mn8847x"
HDS_VENDOR_PACHETE_INCHISE[viper4kv30] = "dinobot-dvb-modules-u57 dinobot-hihalt-u57 dinobot-libs-u57 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u57 firmware-mn8847x"
HDS_VENDOR_PACHETE_INCHISE[protek4kx2] = "dinobot-dvb-modules-u57 dinobot-hihalt-u57 dinobot-libs-u57 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u57 firmware-mn8847x"
# Hitube 4K Pro / Combo Plus (HTB1912A 19.12.2026): the same u57 machine and closed packages as V20/V30/Protek; their
# catalogs files/hds-vendor/hitube4kpro.json and hitube4kplus.json are the viper4kv20 catalog with the model name (the
# generator output for the u57 machinebuilds differs only in that name; the first build checks it with --acoperire)
HDS_VENDOR_PACHETE_INCHISE[hitube4kpro] = "dinobot-dvb-modules-u57 dinobot-hihalt-u57 dinobot-libs-u57 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u57 firmware-mn8847x"
HDS_VENDOR_PACHETE_INCHISE[hitube4kplus] = "dinobot-dvb-modules-u57 dinobot-hihalt-u57 dinobot-libs-u57 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u57 firmware-mn8847x"
# Hitube 4K / Hitube 4K Combo (u55, HTB1912A 19.12.2026): the closed packages of the u55 machine and of the hisi3798mv200
# family (MACHINE_ESSENTIAL_EXTRA_RDEPENDS of dinobot-oem.inc); no firmware-mn8847x (u55 is not in HDS_XBOX_MASINI)
HDS_VENDOR_PACHETE_INCHISE[hitube4k] = "dinobot-dvb-modules-u55 dinobot-hihalt-u55 dinobot-libs-u55 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u55"
HDS_VENDOR_PACHETE_INCHISE[viper4kv40] = "dinobot-dvb-modules-u571 dinobot-hihalt-u571 dinobot-libs-u571 dinobot-opengl-hisi3798mv200 dinobot-partitions-hisi3798mv200 dinobot-showiframe-u571 firmware-mn8847x"
# Vivant DINOBOT 4K mini (u53, CVD1312A 13.12.2026): pachetele inchise ale masinii u53 si ale familiei hisi3798cv200; fara
# firmware-mn8847x (u53 nu e in HDS_XBOX_MASINI). Catalogul files/hds-vendor/dinobot4kmini.json se face dupa constructia
# pachetelor (fa-catalog-vendor.py, specificatia hds-vendor-spec/dinobot.py), inainte de imaginea intreaga.
HDS_VENDOR_PACHETE_INCHISE[dinobot4kmini] = "dinobot-dvb-modules-u53 dinobot-hihalt-u53 dinobot-libs-u53 dinobot-opengl-hisi3798cv200 dinobot-partitions-hisi3798cv200 dinobot-showiframe-u53"
HDS_VENDOR_PACHETE_INCHISE[dm900] = "dreambox-dvb-modules-dm900 dreambox-dvb-modules-dm900-lcd dreambox-dvb-modules-dm900-stb-core firmware-mn8847x flash-scripts libvc5dream libvc5driver tpmd"
HDS_VENDOR_PACHETE_INCHISE[dm920] = "dreambox-dvb-modules-dm920 dreambox-dvb-modules-dm920-lcd dreambox-dvb-modules-dm920-stb-core firmware-mn8847x flash-scripts libvc5dream libvc5driver tpmd"
# Dreambox Two si One (DMT0312A/DRB0412A, catalog MOD0512A 05.12.2026): referinta din surse (pregateste-vendor-dreambox.py,
# sursele aduse de bitbake -c fetch in coada CNS0412A), --acoperire la prima constructie
# DTU1812A (18.12.2026): Dreambox One/Two join HDS_XBOX_MASINI, so hdsatelit-tunere-usb brings the closed firmware-mn8847x
# into the image; its catalog entry is the one of dm900 (allarch, same recipe and package).
HDS_VENDOR_PACHETE_INCHISE[dreamtwo] = "bcm4356-bt-firmware bcmdhd-firmware dreambox-dvb-modules-meson64 dreambox-dvb-modules-meson64-early dreambox-dvb-modules-meson64-firmware dreambox-dvb-modules-meson64-fp dreambox-dvb-modules-meson64-lcd dreambox-dvb-modules-meson64-stb-core firmware-mn8847x flash-scripts meson-mali tpmd"
HDS_VENDOR_PACHETE_INCHISE[dreamone] = "bcm4356-bt-firmware bcmdhd-firmware dreambox-dvb-modules-meson64 dreambox-dvb-modules-meson64-early dreambox-dvb-modules-meson64-firmware dreambox-dvb-modules-meson64-fp dreambox-dvb-modules-meson64-lcd dreambox-dvb-modules-meson64-stb-core firmware-mn8847x flash-scripts meson-mali tpmd"
# Dreambox DM520 (DMB0312A/DRB0412A 04.12.2026): referinta din surse (pregateste-vendor-dreambox.py), --acoperire la prima constructie
HDS_VENDOR_PACHETE_INCHISE[dm520] = "dreambox-dvb-modules-dm520 dreambox-dvb-modules-dm520-stb-core dreambox-secondstage-dm520 firmware-rtl8192cu flash-scripts libvc5dream tpmd"
HDS_VENDOR_PACHETE_INCHISE[gbquad4kpro] = "firmware-aic8800d80 firmware-mn8847x gb-v3ddriver-gb7252pro gigablue-platform-util-gb7252pro"
HDS_VENDOR_PACHETE_INCHISE[vusolo4k] = "firmware-mn8847x vuplus-dvb-proxy-vusolo4k vuplus-libgles-vusolo4k vuplus-platform-util-vusolo4k vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE[vuultimo4k] = "firmware-mn8847x vuplus-dvb-proxy-vuultimo4k vuplus-hdmi-in-helper vuplus-libgles-vuultimo4k vuplus-platform-util-vuultimo4k vuplus-tuner-turbo vuplus-tuner-turbo2 vuplus-wifi-util-vuultimo4k"
HDS_VENDOR_PACHETE_INCHISE[vuuno4k] = "firmware-mn8847x vuplus-dvb-proxy-vuuno4k vuplus-libgles-vuuno4k vuplus-pau vuplus-platform-util-vuuno4k vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE[vuuno4kse] = "firmware-mn8847x vuplus-dvb-proxy-vuuno4kse vuplus-hdmi-in-helper vuplus-libgles-vuuno4kse vuplus-platform-util-vuuno4kse vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE[vuduo4k] = "firmware-mn8847x vuplus-dvb-proxy-vuduo4k vuplus-hdmi-in-helper vuplus-libgles-vuduo4k vuplus-platform-util-vuduo4k vuplus-tuner-turbo vuplus-tuner-turbo2 vuplus-wifi-util-vuduo4k"
HDS_VENDOR_PACHETE_INCHISE[vuduo4kse] = "firmware-mn8847x vuplus-dvb-proxy-vuduo4kse vuplus-hdmi-in-helper vuplus-libgles-vuduo4kse vuplus-platform-util-vuduo4kse vuplus-tuner-turbo vuplus-tuner-turbo2 vuplus-wifi-util-vuduo4kse"
HDS_VENDOR_PACHETE_INCHISE[vuzero4k] = "firmware-mn8847x vuplus-dvb-proxy-vuzero4k vuplus-libgles-vuzero4k vuplus-pau vuplus-platform-util-vuzero4k vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE[vuduo4klite] = "firmware-aic8800d80 firmware-mn8847x vuplus-platform-util-vuduo4klite vuplus-v3ddriver-vuduo4klite"
HDS_VENDOR_PACHETE_INCHISE[vuduo2] = "firmware-mn8847x vuplus-coldboot vuplus-dvb-proxy-vuduo2 vuplus-ethwol vuplus-libgles-vuduo2 vuplus-platform-util-vuduo2 vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE[vusolose] = "firmware-mn8847x vuplus-dvb-proxy-vusolose vuplus-libgles-vusolose vuplus-pau vuplus-platform-util-vusolose"
# Zgemma H8: legatura /usr/lib/hisilicon/ld-linux.so are tinta absoluta; poarta o rezolva in radacina (PRT0212B)
HDS_VENDOR_PACHETE_INCHISE[zgemmah82hplus] = "airdigital-bootargs-3716mv430 airdigital-dvb-modules-h8 airdigital-fastboot-3716mv430 airdigital-libs-3716mv430 airdigital-tntfs-3716mv430 firmware-mn8847x firmware-rtl8192cu"
HDS_VENDOR_PACHETE_INCHISE[zgemmah8se] = "airdigital-bootargs-3798mv200 airdigital-dvb-modules-h8se airdigital-fastboot-3798mv200 airdigital-libs-3798mv200 airdigital-mali-3798mv200 airdigital-tntfs-3798mv200 firmware-mn8847x firmware-rtl8192cu"
# Referinta initiala din surse fixate; --acoperire cere inventarul primei constructii reale.
HDS_VENDOR_PACHETE_INCHISE[novaler4kse] = "firmware-mn8847x maxytec-bootargs-multiboxse maxytec-dvb-modules-multiboxse maxytec-libs-3798mv200 maxytec-mali-3798mv200 maxytec-tntfs-3798mv200"
# MBX0412A: aceeasi referinta din surse pentru Multibox 4K PRO si 4K; --acoperire cere inventarul primei constructii reale.
HDS_VENDOR_PACHETE_INCHISE[novaler4kpro] = "firmware-mn8847x maxytec-bootargs-multiboxpro maxytec-dvb-modules-multiboxpro maxytec-libs-3798mv200 maxytec-mali-3798mv200 maxytec-tntfs-3798mv200"
HDS_VENDOR_PACHETE_INCHISE[novaler4k] = "firmware-mn8847x maxytec-bootargs-multibox maxytec-dvb-modules-multibox maxytec-libs-3798mv200 maxytec-mali-3798mv200 maxytec-tntfs-3798mv200"
# Otex Spider X 4K (SPX1912A, 19.12.2026): reference from the pinned sources (pregateste-vendor-surse.py, hds-vendor-spec/
# octagon-mv300.py), no image built; the first build checks it with the gate and --acoperire. hds-spiderx4k-tuner carries the
# closed gx1133.ko.
HDS_VENDOR_PACHETE_INCHISE[spiderx4k] = "firmware-uwe5621 hds-spiderx4k-tuner octagon-dvb-modules-sx88v2 octagon-hihalt-hisi3798mv300 octagon-libs-sx88v2 octagon-opengl-hisi3798mv300 octagon-partitions-sx88v2 octagon-reader-sx88v2 octagon-showiframe-hisi3798mv300 octagon-tntfs-3798mv300"
# Icone Iron Plus (ICP2012A, 20.12.2026): the closed packages of the machine sf8008, unchanged (same list as [sf8008]);
# hds-ironplus-rc is ours (GPL). The first build checks it with the gate and --acoperire.
HDS_VENDOR_PACHETE_INCHISE[ironplus] = "firmware-mn8847x octagon-dvb-modules-sf8008 octagon-hihalt-hisi3798mv200 octagon-libs-sf8008 octagon-opengl-hisi3798mv200 octagon-partitions-sf8008 octagon-reader-sf8008 octagon-showiframe-hisi3798mv200 octagon-tntfs-3798mv200"
# Qviart DUAL 4K UHD (QVG0412A, 04.12.2026): referinta din surse (pregateste-vendor-surse.py, hds-vendor-spec/dags.py), fara imagine construita; prima constructie o verifica cu poarta si --acoperire
HDS_VENDOR_PACHETE_INCHISE[dual] = "dags-blindscan-utils-hisi3798mv200 dags-bootoptions-dual dags-dvb-modules-dagsmv200 dags-libs-hisi3798mv200 dags-opengl-hisi3798mv200 dags-partitions-dual dags-reader-hisi3798mv200 deepsleep-hisi3798mv200"
# AB-COM PULSe 4K si PULSe 4K MINI (QVG0412A, 04.12.2026): referinte din surse (pregateste-vendor-surse.py, hds-vendor-spec/abcom.py), fara imagine construita; prima constructie le verifica cu poarta si --acoperire
HDS_VENDOR_PACHETE_INCHISE[pulse4k] = "abcom-bootargs-pulse4k abcom-dvb-modules-pulse4k abcom-fastboot-pulse4k abcom-libs-3798mv200 abcom-mali-3798mv200 abcom-tntfs-3798mv200 firmware-mn8847x"
HDS_VENDOR_PACHETE_INCHISE[pulse4kmini] = "abcom-bootargs-pulse4kmini abcom-dvb-modules-pulse4kmini abcom-fastboot-pulse4kmini abcom-libs-3798mv200 abcom-mali-3798mv200 abcom-tntfs-3798mv200 firmware-mn8847x"
# Qviart OG 2S 4K (OGS1712A, 17.12.2026): reference from the pinned sources (pregateste-vendor-surse.py, hds-vendor-spec/qviart.py),
# no image built yet; the first build checks it with the gate and --acoperire. DTU1812A (18.12.2026): og2s4k joins
# HDS_XBOX_MASINI, so hdsatelit-tunere-usb brings the closed firmware-mn8847x into the image; its catalog entry is the one
# of sf8008 (allarch, same recipe and package).
HDS_VENDOR_PACHETE_INCHISE[og2s4k] = "firmware-mn8847x qviart-dvb-modules-og2s4k qviart-hihalt-hisi3798mv300 qviart-libs-og2s4k qviart-opengl-hisi3798mv300 qviart-partitions-og2s4k qviart-reader-og2s4k qviart-showiframe-hisi3798mv300 qviart-tntfs-3798mv300"

# GigaBlue UHD X3 4K (QVG0412A, 04.12.2026): referinta din surse (pregateste-vendor-surse.py, hds-vendor-spec/gigablue-x3.py), fara imagine construita; prima constructie o verifica cu poarta si --acoperire
HDS_VENDOR_PACHETE_INCHISE[gbx34k] = "firmware-mn8847x gb-v3ddriver-gb72604 gigablue-platform-util-gb72604"
# MOD2212A (23.12.2026): GigaBlue UHD QUAD 4K and UHD UE 4K, the "legacy" drivers of gb7252 (not those of the Pro, gb7252pro)
HDS_VENDOR_PACHETE_INCHISE[gbquad4k] = "firmware-mn8847x gb-v3ddriver-gb7252 gigablue-platform-util-gb7252"
HDS_VENDOR_PACHETE_INCHISE[gbue4k] = "firmware-mn8847x gb-v3ddriver-gb7252 gigablue-platform-util-gb7252"
HDS_VENDOR_PACHETE_INCHISE[dm800sev2] = "dreambox-dvb-modules-dm800sev2 tpmd wdog"
# Vu+ Solo2, Vu+ Zero si Vu+ Solo (QVG0412A, 04.12.2026): referinte din surse (pregateste-vendor-surse.py, hds-vendor-spec/vuplus-mips.py), fara imagine construita; prima constructie le verifica cu poarta si --acoperire
HDS_VENDOR_PACHETE_INCHISE[vusolo2] = "vuplus-dvb-proxy-vusolo2 vuplus-libgles-vusolo2 vuplus-platform-util-vusolo2"
HDS_VENDOR_PACHETE_INCHISE[vuzero] = "vuplus-dvb-modules-vuzero vuplus-pau"
HDS_VENDOR_PACHETE_INCHISE[vusolo] = "vuplus-dvb-modules-vusolo"
# Formuler F1 (MDC1912B, 19.12.2026): source reference (pregateste-vendor-surse.py, hds-vendor-spec/formuler.py of mdc1912b-unelte),
# no image built; the first build passes the gate and --acoperire
HDS_VENDOR_PACHETE_INCHISE[formuler1] = "formuler-dvb-modules-formuler1 formuler-v3ddriver-formuler1"
# Miraclebox Premium Mini (MDC1912B; mbmini on inihde, USB stick variant only): source reference (pregateste-vendor-surse.py,
# hds-vendor-spec/ini.py of mdc1912b-unelte), no image built; the board driver dvb.ko (ini-1000-drivers-3.12.1-20160122.zip)
HDS_VENDOR_PACHETE_INCHISE[mbmini] = "ini-dvb-modules-inihde"
# Varianta usb a lui Vu+ Solo SE (VSU1312B, 13.12.2026): completarile sunt in imagine (HDS_COMPLETARI_IN_IMAGINE), deci
# hdsatelit-drivere-feed aduce si tunerele Vu+ Turbo/Turbo2 (HDS_DF_TURBO), pe care imaginea NAND nu le are. Catalogul ei e
# separat, files/hds-vendor/usb/<MACHINEBUILD>.json (acelasi model; fa-catalog-vendor.py --varianta usb), ca poarta NAND sa nu
# ceara pachete absente; fa-imagine-070-model.sh il alege la fel (usb/<model>.json cand varianta e usb si fisierul exista).
HDS_VENDOR_PACHETE_INCHISE_USB[vusolo2] = "vuplus-dvb-proxy-vusolo2 vuplus-libgles-vusolo2 vuplus-platform-util-vusolo2 vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE_USB[vuzero] = "vuplus-dvb-modules-vuzero vuplus-pau vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_PACHETE_INCHISE_USB[vusolose] = "firmware-mn8847x vuplus-dvb-proxy-vusolose vuplus-libgles-vusolose vuplus-pau vuplus-platform-util-vusolose vuplus-tuner-turbo vuplus-tuner-turbo2"
HDS_VENDOR_SUBDIR = "${@'usb/' if d.getVar('HDS_VARIANTA') == 'usb' and d.getVarFlag('HDS_VENDOR_PACHETE_INCHISE_USB', d.getVar('MACHINEBUILD') or '') else ''}"
HDS_VENDOR_REQUIRED_PACKAGES = "${@(d.getVarFlag('HDS_VENDOR_PACHETE_INCHISE_USB', d.getVar('MACHINEBUILD') or '') if d.getVar('HDS_VENDOR_SUBDIR') else d.getVarFlag('HDS_VENDOR_PACHETE_INCHISE', d.getVar('MACHINEBUILD') or '')) or ''}"
HDS_VENDOR_CATALOG = "${@'%s/%s%s.json' % (d.getVar('HDS_VENDOR_DIR'), d.getVar('HDS_VENDOR_SUBDIR'), d.getVar('MACHINEBUILD')) if d.getVar('HDS_VENDOR_REQUIRED_PACKAGES') else ''}"

# Completarile in imagine (0.7.5, 13.11.2026; STADIU-CPL.md): radacina creste cu 78-87 MiB (SF8008 0.7.4: 497,9 + 78,1 MiB).
# Clasele HiSilicon ale producatorilor (octagon-hisi.inc, uclan-hisi.inc, amiko-hisi.inc, gigablue-mv200.inc: 624288 KB;
# dinobot-emmc*.inc, airdigital-arm.inc: 589824 KB) fac ext4-ul userdata/linuxrootfs1 al imaginii de recuperare la marime
# fixa (octagon-emmc_image.bbclass); pe receptor sloturile sunt dosare in partitia userdata (3580 MiB pe SF8008 MINI, 7000
# MiB pe SF8008, Ustym, TRIO, V10). Unde completarile sunt in imagine, minimul devine 768 MiB, ca la GigaBlue TRIO 4K (deja
# in 0.7.4 publicata): ~124 MiB liberi pe SF8008, ~205 pe V20. Atribuire, nu python () {}: functia anonima din image.bbclass
# a pus deja valoarea in comanda (74b160cfc). Suprascrierile pe masina de mai sus (gbtrio4k, h17, h9combo, h9combose) raman.
HDS_ROOTFS_MINIM_MASINA := "${IMAGE_ROOTFS_SIZE}"
# FIN1412A (15.12.2026): 0.8.1 final (toate reparatiile unite) are radacina SF8008 de ~727 MiB, peste limita de 701,3 MiB a
# ext4-ului de 768 MiB; minimul devine 1 GiB, ca la h17/h7 (userdata 7000 MiB pe SF8008, 3580 MiB pe SF8008 MINI).
IMAGE_ROOTFS_SIZE = "${@'1048576' if d.getVar('HDS_COMPLETARI_IN_IMAGINE') == '1' and (d.getVar('HDS_ROOTFS_MINIM_MASINA') or '').strip() in ('589824', '624288') else d.getVar('HDS_ROOTFS_MINIM_MASINA')}"

# Lista licentelor din imagine, facuta la construire (classes/hds-licente.bbclass): /usr/share/hdsatelit/licente,
# citita de ecranul „Licențe” si de pagina web /licente
inherit hds-licente hds-licente-60

# Paza accesului SSH, dupa ce toate pachetele sunt puse si dupa zap_empty_root_password (rootfs-postcommands vine prin
# inherit_defer din image.bbclass, deci un „+=” de aici ar pune paza inaintea ei, iar paza ar gasi inca root:: si ar
# opri constructia; :append o pune la sfarsitul listei): DROPBEAR_EXTRA_ARGS fara -B (logare fara dovada) si fara -w
# (fara root, singurul cont al receptorului), scris din nou numai cu celelalte argumente; apoi constructia se opreste
# daca root are parola goala, daca a ramas -B sau -w, daca telnetd ori inetd sunt in imagine, daca lipsesc piesele
# pachetului hdsatelit-ssh si regula pam_access, daca parola SSH se primeste si din afara retelei de acasa sau daca
# serverul FTP nu e cel al imaginii (vsftpd pornit in rc3, fara anonim, PAM-ul cu reteaua de acasa intai, fara contul
# kids, configurat de opkg: imaginea nu are run-postinsts pentru postinst-uri amanate).
# Ultimele doua paze se leaga de ce pune stratul in imagine: parola numai din reteaua de acasa cand omul isi alege parola
# (hds-ssh-parola are comanda pune) sau cand imaginea are FTP; paza FTP cand vsftpd e in dependintele lui hdsatelit-base
# sau in imagine pe alta cale. Reviziile 0.6.8 pentru alte receptoare (strat-<masina>.txt) iau reteta asta peste stratul
# actualizarii 8, care n-are nici vsftpd, nici parola aleasa: acolo raman celelalte paze.
hds_paza_ssh_rootfs() {
	implicit=${IMAGE_ROOTFS}${sysconfdir}/default/dropbear
	[ -f "$implicit" ] || bbfatal "paza ssh: lipseste /etc/default/dropbear"
	argumente=$(sed -n 's/^DROPBEAR_EXTRA_ARGS=//p' "$implicit" | tail -n 1 | tr -d '"')
	pastrate=
	for a in $argumente; do
		case "$a" in
		-B|-w) ;;
		*) pastrate="$pastrate $a" ;;
		esac
	done
	pastrate=$(echo $pastrate)
	sed -i '/^DROPBEAR_EXTRA_ARGS=/d' "$implicit"
	printf 'DROPBEAR_EXTRA_ARGS="%s"\n' "$pastrate" >> "$implicit"
	for a in $(sed -n 's/^DROPBEAR_EXTRA_ARGS=//p' "$implicit" | tr -d '"'); do
		case "$a" in
		--*) ;;
		-*B*|-*w*) bbfatal "paza ssh: DROPBEAR_EXTRA_ARGS are inca $a" ;;
		esac
	done
	if grep -q '^root::' ${IMAGE_ROOTFS}${sysconfdir}/shadow; then
		bbfatal "paza ssh: root are parola goala in /etc/shadow"
	fi
	if grep -q '^root::' ${IMAGE_ROOTFS}${sysconfdir}/passwd; then
		bbfatal "paza ssh: root are parola goala in /etc/passwd"
	fi
	for s in ${IMAGE_ROOTFS}${sysconfdir}/init.d/telnetd.busybox ${IMAGE_ROOTFS}${sysconfdir}/init.d/inetd.busybox \
		${IMAGE_ROOTFS}${sysconfdir}/rc*.d/*telnetd* ${IMAGE_ROOTFS}${sysconfdir}/rc*.d/*inetd*; do
		if [ -e "$s" ] || [ -L "$s" ]; then
			bbfatal "paza ssh: $s este in imagine (telnet sau inetd)"
		fi
	done
	[ -x ${IMAGE_ROOTFS}${sbindir}/hds-ssh-parola ] || bbfatal "paza ssh: lipseste /usr/sbin/hds-ssh-parola (hdsatelit-ssh)"
	[ -x ${IMAGE_ROOTFS}${sysconfdir}/init.d/hds-ssh ] || bbfatal "paza ssh: lipseste /etc/init.d/hds-ssh (hdsatelit-ssh)"
	ls ${IMAGE_ROOTFS}${sysconfdir}/rc3.d/S*hds-ssh > /dev/null 2>&1 || bbfatal "paza ssh: hds-ssh nu porneste in rc3"
	# regulile pam_access: numai o regula „-” potrivita lasa root fara parola. „Fără parolă în rețeaua locală” vine pornita
	# (acasa se intra direct, ca la celelalte imagini), deci cel mult o regula „-”, pentru root, numai cu retelele de
	# acasa (nicio adresa ALL), apoi + : ALL : ALL pentru toti ceilalti
	regula=${IMAGE_ROOTFS}${sysconfdir}/security/hds-ssh-retea-locala.conf
	[ "$(grep -v '^#' "$regula" | grep . | tail -n 1)" = "+ : ALL : ALL" ] || bbfatal "paza ssh: $regula nu trimite pe ceilalti la parola"
	[ "$(grep -c '^-' "$regula")" -le 1 ] || bbfatal "paza ssh: $regula are mai multe reguli -"
	if grep '^-' "$regula" | grep -qvE '^- : root : 127\.0\.0\.0/8 10\.0\.0\.0/8 172\.16\.0\.0/12 192\.168\.0\.0/16 169\.254\.0\.0/16 '; then
		bbfatal "paza ssh: regula „Fără parolă în rețeaua locală” nu e a retelelor de acasa"
	fi
	if grep '^-' "$regula" | grep -qw ALL; then
		bbfatal "paza ssh: regula „Fără parolă în rețeaua locală” lasa fara parola adrese din afara casei"
	fi
	# Telnet (hdsatelit-ssh r3): numai inetd-ul nostru, numai cu programul de logare care inchide legaturile din afara casei
	telnet_conf=${IMAGE_ROOTFS}${sysconfdir}/hds-telnet-inetd.conf
	if [ -e "$telnet_conf" ]; then
		[ -x ${IMAGE_ROOTFS}${sbindir}/hds-telnet-poarta ] || bbfatal "paza telnet: lipseste /usr/sbin/hds-telnet-poarta"
		[ "$(grep -v '^#' "$telnet_conf" | grep . | grep -c 'telnetd -i -l /usr/sbin/hds-telnet-poarta$')" = 1 ] && \
			[ "$(grep -v '^#' "$telnet_conf" | grep -c .)" = 1 ] || bbfatal "paza telnet: $telnet_conf porneste altceva decat hds-telnet-poarta"
		mai_mult_telnet=", telnet numai din casa (hds-telnet-poarta)"
	fi
	# PAM: pam_permit numai dupa „refuzat” de la comutator SI „reusit” de la rețeaua locala; altfel parola
	grep -q '^auth.*\[perm_denied=ignore default=2\].*pam_access.so.*hds-ssh-retea-locala.conf' \
		${IMAGE_ROOTFS}${sysconfdir}/pam.d/dropbear || bbfatal "paza ssh: /etc/pam.d/dropbear nu are comutatorul pam_access"
	grep -q '^auth.*\[success=ignore default=1\].*pam_access.so.*hds-ssh-retele-locale.conf' \
		${IMAGE_ROOTFS}${sysconfdir}/pam.d/dropbear || bbfatal "paza ssh: /etc/pam.d/dropbear nu are verificarea retelei"
	retele=${IMAGE_ROOTFS}${sysconfdir}/security/hds-ssh-retele-locale.conf
	grep -q '^+ : root : ' "$retele" || bbfatal "paza ssh: $retele nu are rețeaua locala"
	[ "$(grep -v '^#' "$retele" | grep . | tail -n 1)" = "- : ALL : ALL" ] || bbfatal "paza ssh: $retele nu se termina cu - : ALL : ALL"
	[ "$(grep -c 'pam_permit.so' ${IMAGE_ROOTFS}${sysconfdir}/pam.d/dropbear)" = 1 ] || \
		bbfatal "paza ssh: /etc/pam.d/dropbear trebuie sa aiba exact un pam_permit"
	[ -f ${IMAGE_ROOTFS}${base_libdir}/security/pam_access.so ] || bbfatal "paza ssh: lipseste pam_access.so"
	[ -f ${IMAGE_ROOTFS}${base_libdir}/security/pam_permit.so ] || bbfatal "paza ssh: lipseste pam_permit.so"
	# ce pune stratul: FTP (vsftpd in dependintele lui hdsatelit-base sau in imagine) si parola aleasa de om (pune)
	cu_ftp=0
	if [ -e ${IMAGE_ROOTFS}${sbindir}/vsftpd ] || [ -L ${IMAGE_ROOTFS}${sbindir}/vsftpd ]; then
		cu_ftp=1
	elif awk '/^Package: / { p = $2 } /^Depends: / && p == "hdsatelit-base" { print }' ${IMAGE_ROOTFS}/var/lib/opkg/status | \
		sed 's/^Depends://' | tr ',' '\n' | grep -Eq '^[[:space:]]*vsftpd([[:space:]]|$)'; then
		cu_ftp=1
	fi
	cu_parola_aleasa=0
	if grep -q '^pune)' ${IMAGE_ROOTFS}${sbindir}/hds-ssh-parola; then
		cu_parola_aleasa=1
	fi
	acasa="auth requisite pam_access.so accessfile=/etc/security/hds-ssh-retele-locale.conf nodefgroup"
	mai_mult=
	if [ "$cu_parola_aleasa" = 1 ] || [ "$cu_ftp" = 1 ]; then
		# parola SSH numai din reteaua de acasa: randul requisite cu reteaua chiar inaintea lui common-auth
		[ "$(grep -v '^#' ${IMAGE_ROOTFS}${sysconfdir}/pam.d/dropbear | grep . | grep -B 1 'include[[:space:]]*common-auth' | \
			head -n 1 | tr -s ' \t' ' ')" = "$acasa" ] || bbfatal "paza ssh: parola SSH se primeste si din afara retelei de acasa"
		mai_mult="$mai_mult, parola numai din reteaua de acasa"
	fi
	if [ "$cu_ftp" = 1 ]; then
		# FTP: vsftpd pornit in rc3, fara anonim, root prin PAM; PAM-ul incepe cu reteaua de acasa si cere parola
		[ -x ${IMAGE_ROOTFS}${sbindir}/vsftpd ] || bbfatal "paza ftp: lipseste /usr/sbin/vsftpd"
		ls ${IMAGE_ROOTFS}${sysconfdir}/rc3.d/S*vsftpd > /dev/null 2>&1 || bbfatal "paza ftp: vsftpd nu porneste in rc3"
		ftp=${IMAGE_ROOTFS}${sysconfdir}/vsftpd.conf
		[ -f "$ftp" ] || bbfatal "paza ftp: lipseste /etc/vsftpd.conf"
		grep -qx 'anonymous_enable=NO' "$ftp" || bbfatal "paza ftp: vsftpd.conf fara anonymous_enable=NO"
		grep -qx 'local_enable=YES' "$ftp" || bbfatal "paza ftp: vsftpd.conf fara local_enable=YES"
		grep -qx 'pam_service_name=vsftpd' "$ftp" || bbfatal "paza ftp: vsftpd.conf fara pam_service_name=vsftpd"
		# numai IPv4: pam_access 1.7.1 nu potriveste retelele IPv6 cu prefix (::ffff:a.b.c.d ar fi refuzat)
		grep -qx 'listen=YES' "$ftp" && grep -qx 'listen_ipv6=NO' "$ftp" || bbfatal "paza ftp: vsftpd.conf trebuie sa asculte numai pe IPv4"
		pamftp=${IMAGE_ROOTFS}${sysconfdir}/pam.d/vsftpd
		[ -f "$pamftp" ] || bbfatal "paza ftp: lipseste /etc/pam.d/vsftpd"
		[ "$(grep -v '^#' "$pamftp" | grep . | head -n 1 | tr -s ' \t' ' ')" = "$acasa" ] || \
			bbfatal "paza ftp: /etc/pam.d/vsftpd nu incepe cu reteaua de acasa"
		grep -q '^auth[[:space:]]*include[[:space:]]*common-auth' "$pamftp" || bbfatal "paza ftp: /etc/pam.d/vsftpd fara common-auth"
		if grep -q 'nullok' "$pamftp"; then
			bbfatal "paza ftp: /etc/pam.d/vsftpd primeste parola goala (nullok)"
		fi
		[ "$(grep -c 'pam_permit.so' "$pamftp")" = 1 ] || bbfatal "paza ftp: /etc/pam.d/vsftpd trebuie sa aiba exact un pam_permit"
		[ -f ${IMAGE_ROOTFS}${base_libdir}/security/pam_listfile.so ] || bbfatal "paza ftp: lipseste pam_listfile.so"
		# FTP are comutatorul lui (hds-ftp-retea-locala.conf, hdsatelit-ssh r4), cu aceleasi reguli ca la SSH
		regula_ftp=${IMAGE_ROOTFS}${sysconfdir}/security/hds-ftp-retea-locala.conf
		[ -f "$regula_ftp" ] || bbfatal "paza ftp: lipseste $regula_ftp"
		[ "$(grep -v '^#' "$regula_ftp" | grep . | tail -n 1)" = "+ : ALL : ALL" ] || bbfatal "paza ftp: $regula_ftp nu trimite pe ceilalti la parola"
		if grep '^-' "$regula_ftp" | grep -qw ALL; then
			bbfatal "paza ftp: $regula_ftp lasa fara parola adrese din afara casei"
		fi
		[ "$(grep -c '^-' "$regula_ftp")" -le 1 ] || bbfatal "paza ftp: $regula_ftp are mai multe reguli -"
		if grep '^-' "$regula_ftp" | grep -qvE '^- : root : 127\.0\.0\.0/8 10\.0\.0\.0/8 172\.16\.0\.0/12 192\.168\.0\.0/16 169\.254\.0\.0/16 '; then
			bbfatal "paza ftp: regula FTP fara parola nu e a retelelor de acasa"
		fi
		grep -q 'accessfile=/etc/security/hds-ftp-retea-locala.conf' "$pamftp" || bbfatal "paza ftp: /etc/pam.d/vsftpd fara comutatorul FTP"
		if grep -q '^kids:' ${IMAGE_ROOTFS}${sysconfdir}/passwd; then
			bbfatal "paza ftp: contul kids e in imagine"
		fi
		stare=$(awk '/^Package: / { p = $2 } /^Status: / && p == "vsftpd" { print; exit }' ${IMAGE_ROOTFS}/var/lib/opkg/status)
		[ "$stare" = "Status: install ok installed" ] || bbfatal "paza ftp: vsftpd nu e configurat in opkg ($stare)"
		mai_mult="$mai_mult, FTP vsftpd fara anonim"
	fi
	# common-auth (libpam-runtime): randul pam_unix fara nullok si nullok_secure. nullok_secure nu e cunoscut de pam_unix
	# 1.7.1 (fiecare logare cu parola ar scrie „unrecognized option” in jurnal), iar nullok ar primi o parola goala; fara
	# ele, un camp gol in /etc/shadow nu deschide nimic
	comun=${IMAGE_ROOTFS}${sysconfdir}/pam.d/common-auth
	[ -f "$comun" ] || bbfatal "paza ssh: lipseste /etc/pam.d/common-auth"
	sed -i -E '/pam_unix\.so/ s/[[:space:]]+nullok(_secure)?([[:space:]]|$)/\2/g' "$comun"
	if grep -Eq '^[^#]*pam_unix\.so.*[[:space:]]nullok' "$comun"; then
		bbfatal "paza ssh: /etc/pam.d/common-auth primeste inca parola goala (nullok)"
	fi
	bbnote "paza ssh: DROPBEAR_EXTRA_ARGS=\"$pastrate\", root fara parola goala, fara nullok, fara busybox-telnetd si busybox-inetd${mai_mult_telnet:-}$mai_mult"
}
ROOTFS_POSTPROCESS_COMMAND:append = " hds_paza_ssh_rootfs"

# Paza imaginii mici (0.7.4, 10.11.2026; lucru-sesiune/oe-60/imagine-mica/PROIECT-IMAGINE-MICA.md, riscul 5): ce s-a
# scos din imagine nu are voie sa revina prin dependintele altui pachet (requests aducea chardet, outcome aducea pytest),
# iar limbile si afisajul color trebuie sa fie exact cele hotarate. Citeste starea opkg si dosarele radacinii facute:
# - niciun pachet din HDS_SCOASE_DIN_IMAGINE si niciun hds-ocr-* (recunoasterea textului vine din feed, la cerere), in afara de
#   OCR on models with bundled extras (including ZGEMMA H8 NAND, excluding MIPS).
# - cataloagele din /usr/share/enigma2/po: exact HDS_LIMBI_NATIVE (conf/distro/hdsatelit.conf), fara niciun pachet
#   enigma2-hdsatelit-po-*; pe hdsflashmic exact romana si engleza (pachetele po-ro si po-en);
# - /usr/share/enigma2/HDSatelit/afisaj-color numai unde HDS_AFISAJ_COLOR = 1.
HDS_SCOASE_DIN_IMAGINE = "python3-pytest python3-pygments python3-chardet hds-ocr hds-ocr-modele"

# SUB0512A (05.12.2026): traducerea subtitrarilor pe receptor (hds-traducator + modelele OPUS-MT hds-traducere-model-*)
# se construieste odata cu imaginea, NUMAI pentru feed (receptorul le aduce singur cand omul alege „Pe receptor”), si
# numai pe ARM cu NEON sau AArch64 (unde masuratoarea arata ca tine pasul); nu intra in imagine.
EXTRA_IMAGEDEPENDS:append = "${@' hds-traducator hds-traducere-modele' if ((d.getVar('TARGET_ARCH') or '').startswith('arm') and 'neon' in (d.getVar('TUNE_FEATURES') or '').split()) or (d.getVar('TARGET_ARCH') or '') == 'aarch64' else ''}"
python hds_paza_imagine_mica () {
    import os
    rad = d.getVar('IMAGE_ROOTFS')
    flashmic = 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':')
    instalate = set()
    pachet = None
    with open(os.path.join(rad, 'var', 'lib', 'opkg', 'status'), encoding='utf-8', errors='replace') as f:
        for rand in f:
            if rand.startswith('Package:'):
                pachet = rand.split(':', 1)[1].strip()
            elif rand.startswith('Status:') and pachet and rand.split()[-1:] == ['installed']:
                instalate.add(pachet)
    if not instalate:
        bb.fatal('paza imaginii mici: starea opkg din radacina nu are niciun pachet instalat')
    # completarile in imagine (0.7.5, HDS_COMPLETARI_IN_IMAGINE): limbile din feed, OCR si driverele din feed TREBUIE sa fie
    # in imagine; pe celelalte masini, ca inainte, nu au voie
    # pe Solo SE prin USB / chkroot (hdsusb) flashmic e fals si HDS_COMPLETARI_IN_IMAGINE e 1: cele 30 de limbi si driverele,
    # fara OCR (MIPS); pe Solo SE NAND (hdsflashmic) nimic din completari
    completari = d.getVar('HDS_COMPLETARI_IN_IMAGINE') == '1' and not flashmic
    ocr_ok = completari and not (d.getVar('TARGET_ARCH') or '').startswith('mips')
    scoase = sorted(p for p in instalate if (p in (d.getVar('HDS_SCOASE_DIN_IMAGINE') or '').split()
        or p.startswith('hds-ocr-')) and not (ocr_ok and p.startswith('hds-ocr')))
    if scoase:
        bb.fatal('paza imaginii mici: pachete scoase din imagine au revenit (prin dependintele altora): %s' % ' '.join(scoase))
    po = os.path.join(rad, 'usr', 'share', 'enigma2', 'po')
    cataloage = sorted(n for n in (os.listdir(po) if os.path.isdir(po) else [])
        if os.path.isfile(os.path.join(po, n, 'LC_MESSAGES', 'enigma2.mo')))
    pachete_po = sorted(p for p in instalate if p.startswith('enigma2-hdsatelit-po-'))
    if flashmic:
        asteptate, asteptate_po = ['en', 'ro'], ['enigma2-hdsatelit-po-en', 'enigma2-hdsatelit-po-ro']
    else:
        asteptate = sorted((d.getVar('HDS_LIMBI_NATIVE') or '').split())
        asteptate_po = sorted('enigma2-hdsatelit-po-' + l for l in asteptate)
    if completari:
        # toate limbile: cele native in enigma2-hdsatelit, celelalte HDS_LIMBI_FEED_NUMAR in pachetele lor (po-toate exista
        # numai pe hdsflashmic)
        cu_pachet = sorted(p[len('enigma2-hdsatelit-po-'):] for p in pachete_po)
        numar = int(d.getVar('HDS_LIMBI_FEED_NUMAR') or '0') + len((d.getVar('HDS_LIMBI_NATIVE') or '').split())
        if len(cu_pachet) != numar:
            bb.fatal('paza imaginii mici: completarile in imagine cer %d pachete de limbi, sunt: %s' % (numar,
                ' '.join(pachete_po) or '-'))
        asteptate = sorted(set(asteptate) | set(cu_pachet))
        asteptate_po = pachete_po
        lipsa = [p for p in (['hds-ocr', 'hds-ocr-modele'] if ocr_ok else []) + ['hdsatelit-drivere-feed'] if p not in instalate]
        if lipsa or (ocr_ok and not os.access(os.path.join(rad, 'usr', 'bin', 'hds-ocr'), os.X_OK)):
            bb.fatal('paza imaginii mici: completarile in imagine, dar lipsesc: %s' % (' '.join(lipsa) or 'usr/bin/hds-ocr'))
    if not asteptate or cataloage != asteptate:
        bb.fatal('paza imaginii mici: limbile din imagine sunt %s, asteptate %s' % (' '.join(cataloage) or '-',
            ' '.join(asteptate) or '-'))
    if pachete_po != asteptate_po:
        bb.fatal('paza imaginii mici: pachetele limbilor din imagine sunt %s, asteptate %s' % (' '.join(pachete_po) or '-',
            ' '.join(asteptate_po) or '-'))
    afisaj = os.path.isdir(os.path.join(rad, 'usr', 'share', 'enigma2', 'HDSatelit', 'afisaj-color'))
    # FIN1412A (15.12.2026): pe modelele fara LCD color, AFC1512A pune in imagine subsetul pentru telefon/tableta
    # (enigma2-hdsatelit-afisaj-tableta) in acelasi dosar; atunci dosarul e asteptat.
    if afisaj != (d.getVar('HDS_AFISAJ_COLOR') == '1' or 'enigma2-hdsatelit-afisaj-tableta' in instalate):
        bb.fatal('paza imaginii mici: afisajul color %s in imagine, HDS_AFISAJ_COLOR=%s' % ('este' if afisaj else 'lipseste',
            d.getVar('HDS_AFISAJ_COLOR')))
    bb.note('paza imaginii mici: %d limbi in imagine, afisajul color %s, completarile %s, fara %s' % (len(cataloage),
        'da' if afisaj else 'nu', 'in imagine' if completari else 'din feed', ' '.join(p for p in
        (d.getVar('HDS_SCOASE_DIN_IMAGINE') or '').split() if not (ocr_ok and p.startswith('hds-ocr')))))
}
ROOTFS_POSTPROCESS_COMMAND:append = " hds_paza_imagine_mica"

# Paza de model: receptorul pentru care e construita imaginea. Regulile stau ca date, cate un fisier pe model, in
# hdsatelit-modele/<MACHINEBUILD> (viper4kv20 confirmat; viper4kv30 si viper4kv40 cu confirmat=nu). Din ele se scriu:
# - /etc/hdsatelit-model in imagine: regulile citite la pornire de garda din enigma2.sh si de
#   Components/HdsPazaModel.py (pe alt receptor nimic nu scrie pe partitii si interfata arata numai mesajul);
# - e2/update/hdsatelit-model in zip: aceleasi randuri plus imageversion si sumele SHA-256 ale lui kernel.bin si
#   rootfs.tar.bz2, verificat inainte de orice scriere facuta de imagine (actualizarea din meniu) si de scripturile
#   pregateste-imagine si urca-pe-stick.
# Amprenta, ordinea cheilor si de ce fiecare: in capul fisierelor din hdsatelit-modele/. Un MACHINEBUILD fara fisier nu
# are imagine (reteta e sarita: "nu exista reguli"); un fisier stricat (cheie necunoscuta sau lipsa, rand fara =, masina
# sau locul nucleului ori al sistemului diferite de ale masinii) opreste constructia.
HDS_MODELE_DOSAR := "${THISDIR}/hdsatelit-modele"
# cheile fisierului de reguli -> variabilele retetei; cele cu ? pot lipsi (gol = randul nu se scrie)
HDS_MODEL_CHEI = "format:HDS_MODEL_FORMAT distro:HDS_MODEL_DISTRO model:HDS_MODEL_NUME machine:HDS_MODEL_MASINA \
	machinebuild:HDS_MODEL_MACHINEBUILD chip:HDS_MODEL_CIP boxtype:HDS_MODEL_BOXTYPE hw:HDS_MODEL_HW \
	partitions:HDS_MODEL_PARTITII kernel_part:HDS_MODEL_KERNEL_PART kernel_kib:HDS_MODEL_KERNEL_KIB \
	rootfs_part:HDS_MODEL_ROOTFS_PART upd_path?:HDS_MODEL_UPD_PATH emmc_min_kib?:HDS_MODEL_EMMC_MIN \
	emmc_max_kib?:HDS_MODEL_EMMC_MAX confirmat?:HDS_MODEL_CONFIRMAT \
	kernel_name?:HDS_MODEL_KERNEL_NAME rootfs_name?:HDS_MODEL_ROOTFS_NAME familie?:HDS_MODEL_FAMILIE \
	stocare?:HDS_MODEL_STOCARE model_id?:HDS_MODEL_ID alta_placa?:HDS_MODEL_ALTA_PLACA"

python () {
    import os
    mb = d.getVar('MACHINEBUILD') or ''
    cale = os.path.join(d.getVar('HDS_MODELE_DOSAR'), mb)
    if not mb or '/' in mb or not os.path.isfile(cale):
        raise bb.parse.SkipRecipe('paza de model: nu exista reguli pentru MACHINEBUILD=%s (hdsatelit-modele/%s)' % (mb, mb))
    chei = {}
    for c in d.getVar('HDS_MODEL_CHEI').split():
        k, v = c.split(':')
        chei[k.rstrip('?')] = (v, k.endswith('?'))
    reguli = {}
    with open(cale, encoding='utf-8') as f:
        for nr, rand in enumerate(f.read().splitlines(), 1):
            if not rand.strip() or rand.startswith('#'):
                continue
            k, egal, v = rand.partition('=')
            if not egal or k not in chei or k in reguli or v != v.strip():
                bb.fatal('paza de model: hdsatelit-modele/%s randul %d nu e o regula buna: %r' % (mb, nr, rand[:80]))
            reguli[k] = v
    for k, (var, poate_lipsi) in chei.items():
        if not poate_lipsi and not reguli.get(k):
            bb.fatal('paza de model: hdsatelit-modele/%s nu are %s=' % (mb, k))
        d.setVar(var, reguli.get(k, ''))
    asteptat = {'format': '1', 'distro': d.getVar('DISTRO_NAME'), 'machinebuild': mb, 'machine': d.getVar('MACHINE'),
        'kernel_part': d.getVar('MTD_KERNEL'), 'rootfs_part': d.getVar('MTD_ROOTFS')}
    for k, v in asteptat.items():
        if reguli[k] != v:
            bb.fatal('paza de model: hdsatelit-modele/%s are %s=%s, constructia are %s' % (mb, k, reguli[k], v))
    for k in ('emmc_min_kib', 'emmc_max_kib'):
        if k in reguli and not reguli[k].isdigit():
            bb.fatal('paza de model: hdsatelit-modele/%s: %s= poate fi numai cifre (KiB)' % (mb, k))
    # numele partitiilor nucleului si ale sistemului (garda de la 0.6.3, V10): amandoua sau niciunul, numai litere,
    # cifre si _ (ca reguliValide din Components/HdsPazaModel.py); fara ele garda cauta kernel si rootfs
    import re
    # model_id= (VU1, 12.11.2026; forma de pe modele-noi-unelte-071): placile al caror tip din driver e comun mai
    # multor modele (Vu+ Duo 4K Lite: boxtype=vuplus, scris la pornire de vuplus-ddbootup) cer modelul exact
    if 'model_id' in reguli and not re.fullmatch(r'[a-z0-9]+', reguli['model_id']):
        bb.fatal('paza de model: model_id trebuie sa aiba numai litere mici si cifre')
    identitati = {'vuduo4klite': 'duo4klite'}
    identitati['gbquad4kpro'] = 'gbquad4kpro'  # GigaBlue UHD Quad 4K Pro (ALFA, 12.11.2026): gbmodel scris de gigablue-ddbootup
    identitati['gbx34k'] = 'gbx34k'  # GigaBlue UHD X3 4K (MGX, 12.11.2026): gbmodel scris de driver si de gigablue-ddbootup
    identitati.update({model: model for model in ('gbquad4k', 'gbue4k')})
    identitati.update({model: model for model in ('gtcombo', 'gtxcombo')})
    identitati['xcyber'] = 'gtxcombo'  # XCONN X-CYBER (AML1312A): dts-ul lui are si compatibilul gtmedia,gtx-combo
    identitati['hk1box'] = 'hk1box'  # HK1 BOX S905X3 (AML1312A): cutie TV, dts-ul nostru are compatibilul hk1,hk1box
    # STARNET Twin 4000 (TWF1712A): the board twin4000 (DT model "STARNET Twin 4000", our compatible starnet,twin4000)
    identitati['starnet-twin4000'] = 'twin4000'
    if mb in ('gtcombo', 'gtxcombo', 'xcyber', 'hk1box', 'starnet-twin4000') and reguli.get('familie') != 'amlogic-sm1':
        bb.fatal('paza de model: GT Media necesita familia amlogic-sm1')
    # X96 mini S905W (CTV1912A): TV box on the generic GXL SD image, the board is the mainline P281 device tree
    identitati['x96mini'] = 'p281'
    if (mb == 'x96mini') != (reguli.get('familie') == 'amlogic-gx'):
        bb.fatal('paza de model: the amlogic-gx family is only the X96 mini (x96mini) and the X96 mini needs it')
    identitati['gbtrio4kpro'] = 'gbtrio4kpro'  # GigaBlue UHD TRIO 4K PRO (GBT0112A): boxtype and gbmodel from hi-dvb.ko
    if mb in identitati and reguli.get('model_id') != identitati[mb]:
        bb.fatal('paza de model: %s cere model_id=%s' % (mb, identitati[mb]))
    # alta_placa= (GRD082, 25.12.2026): the names that the loader of another receiver writes in MODEL= (/proc/cmdline). In the family of the
    # SF8008 nothing else tells sister boards apart. The closed board program and the interface of this image do not start on those boards
    # (enigma2.sh, S05 and Components/HdsPazaModel.py only read this row). It comes only with a written image, never with a package.
    if 'alta_placa' in reguli and (not re.fullmatch(r'[a-z0-9]+(,[a-z0-9]+)*', reguli['alta_placa']) or mb in reguli['alta_placa'].split(',')):
        bb.fatal('paza de model: hdsatelit-modele/%s: alta_placa= are nume despartite prin virgula, fara masina insasi' % mb)
    nume = [k for k in ('kernel_name', 'rootfs_name') if k in reguli]
    if nume and len(nume) != 2:
        bb.fatal('paza de model: hdsatelit-modele/%s: kernel_name= si rootfs_name= vin impreuna' % mb)
    for k in nume:
        if not re.fullmatch(r'[A-Za-z0-9_]+', reguli[k]):
            bb.fatal('paza de model: hdsatelit-modele/%s: %s= poate avea numai litere, cifre si _' % (mb, k))
    if reguli.get('confirmat', 'nu') != 'nu':
        bb.fatal('paza de model: hdsatelit-modele/%s: confirmat= poate fi numai nu (sau lipsa = confirmat)' % mb)
    # familie=broadcom (Vu+ 4K, lotul vuplus4k): garda citeste cipul, tipul placii si locul sistemului din alte noduri
    # (Components/HdsPazaModel.py si tools/enigma2.sh.in); fara cheie = HiSilicon, ca pana acum
    # RBX2012A: familie=rockchip (HK1 RBOX R1): board and chip from our device tree only (HdsPazaModel.placaRk)
    if reguli.get('familie', 'hisilicon') not in ('broadcom', 'hisilicon', 'meson64', 'amlogic-sm1', 'amlogic-gx', 'rockchip'):
        bb.fatal('paza de model: hdsatelit-modele/%s: familie= poate fi broadcom, hisilicon, meson64, amlogic-sm1, amlogic-gx sau rockchip (lipsa = HiSilicon)' % mb)
    if (mb == 'hk1rboxr1') != (reguli.get('familie') == 'rockchip'):
        bb.fatal('paza de model: familia rockchip e numai a masinii hk1rboxr1')
    # stocare=nand (Vu+ Solo SE, lotul mips-solose 06.11.2026): memoria interna e NAND (partitii mtdN in /proc/mtd), nu
    # eMMC; garda citeste atunci cipul, tipul placii si partitiile din alta parte (capul lui hdsatelit-modele/vusolose).
    # Lipsa = eMMC, ca pana acum. Nucleul si sistemul trebuie sa fie partitii mtd, iar masina sa fie una cu memorie mica.
    if 'stocare' in reguli:
        if reguli['stocare'] != 'nand':
            bb.fatal('paza de model: hdsatelit-modele/%s: stocare= poate fi numai nand (sau lipsa = eMMC)' % mb)
        for k in ('kernel_part', 'rootfs_part'):
            if not re.fullmatch(r'mtd[0-9]+', reguli[k]):
                bb.fatal('paza de model: hdsatelit-modele/%s: cu stocare=nand, %s= trebuie sa fie mtdN' % (mb, k))
        # DSE0512A (05.12.2026): si varianta usb a masinilor cu pornirea mica a noastra in NAND (HDS_MASINI_STICK_PROPRIU:
        # DM500HD, DM800SE): in NAND stau numai nucleul si pornirea mica, sistemul e pe stick sau disc, ca la Solo SE pe stick
        if ('hdsflashmic' not in (d.getVar('OVERRIDES') or '').split(':')
                and not (d.getVar('HDS_VARIANTA') == 'usb' and (mb in ('vusolose', 'vusolo2', 'vuzero', 'mbmini')
                    or d.getVar('MACHINE') in (d.getVar('HDS_MASINI_STICK_PROPRIU') or '').split()))
                and d.getVar('MACHINE') not in (d.getVar('HDS_MASINI_NAND_MARE') or '').split()):
            bb.fatal('paza de model: hdsatelit-modele/%s are stocare=nand, dar masina %s nu e in HDS_MASINI_FLASH_MIC '
                '(conf/distro/hdsatelit.conf)' % (mb, d.getVar('MACHINE')))
}

# Dosarul imaginii in zip, acelasi pe toate modelele: e2/update (acolo cauta actualizarea din meniu,
# Screens/HdsSoftwareUpdate.py, si acolo pune reteta marcajul). Stratul masinii da pe V30 amiko/${MACHINE}; pe V20 si V40
# e chiar e2/update. In imagine nu intra fisierul de informatii al masinii din /usr/lib, deci valoarea tine numai de zip.
IMAGEDIR = "e2/update"
# Receptoarele Broadcom (lotul vuplus4k): incarcatorul lor citeste de pe stick numai dosarul masinii, deci acolo ramane
# dosarul din stratul masinii. Vu+: vuplus/${UPDATE_DIR} (vuplus.inc, IMAGEDIR ?=; vusolo4k.conf face cu el _usb.zip in
# IMAGE_CMD:tar:prepend si sterge apoi dosarul vuplus). AX HD51: hd51 (gfutures-oem.inc, randul ax51; gfutures-arm.inc
# face _multi.zip si _recovery_emmc.zip in IMAGE_CMD:hdemmc:append). Actualizarea din meniu (Screens/HdsSoftwareUpdate.py)
# cauta kernel.bin, deci pe Vu+ (kernel_auto.bin) nu gaseste pachetul si nu scrie nimic: imaginea se pune de pe stick.
IMAGEDIR:vusolo4k = "vuplus/${UPDATE_DIR}"
IMAGEDIR:vuuno4k = "vuplus/${UPDATE_DIR}"
IMAGEDIR:vuultimo4k = "vuplus/${UPDATE_DIR}"
IMAGEDIR:vuuno4kse = "vuplus/${UPDATE_DIR}"
IMAGEDIR:vuzero4k = "vuplus/${UPDATE_DIR}"
IMAGEDIR:vuduo4k = "vuplus/${UPDATE_DIR}"
IMAGEDIR:vuduo4kse = "vuplus/${UPDATE_DIR}"
# Vu+ Duo 4K Lite (VU1): stratul meta-vuplusde nu are UPDATE_DIR; vuplus.inc al lui da IMAGEDIR ?= "vuplus/duo4klite",
# dosarul pe care il cauta incarcatorul pe stick (si imaginea oficiala VU+ oe-20261009)
IMAGEDIR:vuduo4klite = "vuplus/duo4klite"
# GigaBlue UHD Quad 4K Pro (ALFA): aceeasi masina OE ca Quad 4K (gb7252), cu dosarul lui pe stick (IMAGEDIR din
# gigablue-oem.inc, randul gbquad4kpro)
IMAGEDIR:gbquad4kpro = "gigablue/quad4kpro"
# GigaBlue UHD X3 4K (MGX): dosarul de pe stick din gigablue-oem.inc, randul gbx34k
IMAGEDIR:gbx34k = "gigablue/x34k"
# Edision OS mio 4K+, OS mini 4K, OS mio 4K (MED, 13.11.2026): dosarul de pe stick = numele masinii (IMAGEDIR din
# meta-edision/conf/machine/include/edision.inc), ca arhivele OE-Alliance publice
IMAGEDIR:osmio4kplus = "osmio4kplus"
IMAGEDIR:osmini4k = "osmini4k"
IMAGEDIR:osmio4k = "osmio4k"
# WWIO BRE2ZE 4K (BRZ2012A, 20.12.2026): same machine hd51, but OE-Alliance gives MACHINEBUILD bre2ze4k its own folder
# (gfutures-oem.inc, IMAGEDIR line bre2ze4k), like the public archives. MACHINEOVERRIDES puts bre2ze4k before hd51, so an
# IMAGEDIR:bre2ze4k would lose to IMAGEDIR:hd51; the choice is made here, ax51 keeps "hd51".
IMAGEDIR:hd51 = "${@'bre2ze4k' if d.getVar('MACHINEBUILD') == 'bre2ze4k' else 'hd51'}"
# Axas E4HD Ultra 4K (MDA1912B): e4hd (ceryon-oem.inc, line e4hdultra)
IMAGEDIR:e4hdultra = "e4hd"
# Zgemma H17 COMBO (MH7): zgemma/h17 (IMAGEDIR din airdigital-oem.inc, randul zgemmah17combo; H17 TWIN e aceeasi masina h17
# cu alt MACHINEBUILD si alt dosar, zgemma/h17twin, deci suprascrierea e pe MACHINEBUILD; imaginile publice OE-Alliance
# 6.0 au _multi.zip cu zgemma/h17/{imageversion,kernel.bin,rootfs.tar.bz2} si _recovery_emmc.zip cu zgemma/h17/disk.img)
IMAGEDIR:zgemmah17combo = "zgemma/h17"
# Zgemma H17 TWIN (MDC1912B, 19.12.2026): the same h17 machine, IMAGEDIR zgemma/h17twin (airdigital-oem.inc, zgemmah17twin row)
IMAGEDIR:zgemmah17twin = "zgemma/h17twin"
# Vivant DINOBOT 4K mini (CVD1312A, 13.12.2026; masina u53, Hi3798CV200): dinobot/u53 (IMAGEDIR din dinobot-oem.inc, randul
# dinobot4kmini). Un receptor venit de pe imaginile OE-Alliance are in deviceinfo eticheta /dinobot/u53, iar tabelul din
# showiframe-ul u53 da tot /dinobot/u53, deci Maintenance Mode cauta pe stick acest dosar: cu e2/update prima instalare de
# pe stick n-ar gasi imaginea. Actualizarea din meniu ia orice dosar cu kernel.bin si rootfs.tar.bz2 (_radacinaPachet).
IMAGEDIR:dinobot4kmini = "dinobot/u53"
# Hitube 4K / Hitube 4K Combo (HTB1912A, 19.12.2026; machine u55, Hi3798MV200 on NAND): dinobot/u55 (IMAGEDIR of
# dinobot-oem.inc, the hitube4k row; upd_path of the guard). dinobot-ubi.inc makes ${IMAGE_NAME}_usb.zip with
# dinobot/u55/{uImage,rootfs.bin,imageversion,noforce}, the folder the boot loader looks for on a USB stick.
IMAGEDIR:hitube4k = "dinobot/u55"
# Dreambox DM900 si DM920 (MDM dm900 imagedir): IMAGE_CMD:tar:prepend din dm900.conf / dm920.conf face
# ${IMAGE_NAME}_mmc.zip cu ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion} si sterge apoi dosarul; dosarul ramane al
# masinii, ca in imaginile OE-Alliance pentru aceste aparate (dm900/, dm920/). In Rescue Mode se urca rootfs.tar.bz2 (Dream
# flash-tarball il desface pe mmcblk0p2 si ruleaza postinst-ul kernel-image, care scrie /boot/zImage pe mmcblk0p1).
IMAGEDIR:dm900 = "dm900"
IMAGEDIR:dreamone = "dreamone"
IMAGEDIR:dreamtwo = "dreamtwo"
IMAGEDIR:dm920 = "dm920"
# Vu+ Solo SE (lotul mips-solose, 06.11.2026): incarcatorul CFE cauta imaginea pe stick numai in vuplus/solose
# (UPDATE_DIR din vusolose.conf), deci zip-ul _usb.zip pastreaza dosarul masinii.
IMAGEDIR:vusolose = "vuplus/${UPDATE_DIR}"
# Zgemma Star S (MSS, 12.11.2026; masina sh1, meta-airdigital): zgemma/sh1 (IMAGEDIR din airdigital-oem.inc; imaginile
# publice OE-Alliance 6.0 pentru sh1 au _usb.zip cu zgemma/sh1/{kernel.bin,rootfs.bin,splash.bin,imageversion,noforce})
IMAGEDIR:sh1 = "zgemma/sh1"
# Vu+ Solo2 (MS2, 12.11.2026): la fel, vuplus/solo2 (UPDATE_DIR din vusolo2.conf)
IMAGEDIR:vusolo2 = "vuplus/${UPDATE_DIR}"
# Vu+ Duo2 (V22, 14.11.2026): la fel, vuplus/duo2 (UPDATE_DIR din vuduo2.conf)
IMAGEDIR:vuduo2 = "vuplus/${UPDATE_DIR}"
# Formuler F1 (MDC1912B): formuler1 (formuler.inc, IMAGEDIR ?= ${MACHINE}), the folder the Formuler loader reads on the stick
IMAGEDIR:formuler1 = "formuler1"
# Vu+ Zero (MVZ, 12.11.2026): la fel, vuplus/zero (UPDATE_DIR din vuzero.conf)
IMAGEDIR:vuzero = "vuplus/${UPDATE_DIR}"
# Zgemma H9 COMBO si H9 TWIN (MH9): meniul de recuperare al producatorului cauta pe stick dosarul h9combo
# (IMAGEDIR din airdigital-oem.inc; airdigital-emmc.inc face ${IMAGE_NAME}_multi.zip cu h9combo/{uImage,rootfs.tar.bz2,
# imageversion,force_h9combo_READ.ME} si unforce_h9combo.txt)
IMAGEDIR:h9combo = "h9combo"
# Novaler Multibox 4K PRO (MNP): meniul de recuperare al producatorului cauta pe stick dosarul multiboxpro (IMAGEDIR din
# maxytec-oem.inc; maxytec-hisil-3798mv200.inc face ${IMAGE_NAME}_multi.zip cu multiboxpro/{uImage,rootfs.tar.bz2,
# imageversion,force_multiboxpro_READ.ME} si unforce_multiboxpro.txt)
IMAGEDIR:multiboxpro = "multiboxpro"
# Novaler Multibox 4K SE (MNS, 12.11.2026; masina multiboxse, MACHINEBUILD novaler4kse, meta-maxytec): meniul de
# recuperare al producatorului cauta pe stick dosarul multiboxse (IMAGEDIR din maxytec-oem.inc; IMAGE_CMD:maxytecfastboot8gb
# din maxytec-hisil-3798mv200.inc face ${IMAGE_NAME}_multi.zip cu multiboxse/{uImage,rootfs.tar.bz2,imageversion,
# force_multiboxse_READ.ME} si unforce_multiboxse.txt).
IMAGEDIR:multiboxse = "multiboxse"
# multiboxse.conf si maxytec-hisil-3798mv200.inc scriu MTD_ROOTFS = mmcblk0p20, dar p20 e linuxkernel2 (bootargs-ul
# producatorului, multiboxse-bootargs-20221130, sha256 107436ce: ...16M(linuxkernel1),16M(linuxkernel2),...,-(userdata)),
# iar pornirea scrisa de clasa masinii (maxytec-fastboot8gb_image.bbclass, STARTUP si STARTUP_LINUX_1) e
# root=/dev/mmcblk0p23 rootsubdir=linuxrootfs1 kernel=/dev/mmcblk0p19. Garda compara MTD_ROOTFS cu rootfs_part, deci aici
# locul real; clasa masinii nu citeste MTD_ROOTFS (p23 e scris de mana in ea). enigma.info (alta reteta) ramane cu p20, ca
# la imaginile publice ale masinii.
MTD_ROOTFS:multiboxse = "mmcblk0p23"
# Novaler Multibox 4K (ALF, 16.11.2026; masina multibox, MACHINEBUILD novaler4k, meta-maxytec): ca Multibox 4K SE de mai
# sus, rand cu rand (multibox.conf e multiboxse.conf cu alt NAME; tabela din multibox-bootargs-20221130, sha256 c40e6de8, e
# aceeasi): meniul de recuperare cauta pe stick dosarul multibox (IMAGEDIR din maxytec-oem.inc), iar sistemul e pe p23
# (STARTUP_LINUX_1 al clasei maxytec-fastboot8gb_image), nu pe p20 cum scrie multibox.conf.
IMAGEDIR:multibox = "multibox"
MTD_ROOTFS:multibox = "mmcblk0p23"
# AB-COM PULSe 4K si PULSe 4K MINI (MPU, 12.11.2026): meniul de recuperare al producatorului cauta pe stick dosarul
# masinii (IMAGEDIR = "${MACHINE}" in pulse4k.conf si pulse4kmini.conf; IMAGE_CMD:abfastboot8gb:append din
# abcom-hisil-3798mv200.inc face ${IMAGE_NAME}_mmc.zip cu pulse4k/{uImage,rootfs.tar.bz2,imageversion,
# force_pulse4k_READ.ME} si unforce_pulse4k.txt; la fel pulse4kmini)
IMAGEDIR:pulse4k = "pulse4k"
IMAGEDIR:pulse4kmini = "pulse4kmini"
# Zgemma H9 TWIN SE si H9 COMBO SE (MHS): meniul de recuperare cauta dosarul h9combose (imaginile publice OE-Alliance 6.0
# pentru zgemmah9twinse: h9combose/{uImage,rootfs.tar.bz2,imageversion,force_h9combose_READ.ME} si unforce_h9combose.txt)
IMAGEDIR:h9combose = "h9combose"

# the rules as key=value lines on stdout, in the order of the rules file; upd_path and confirmat only when the model has them
# (so are emmc_min_kib and emmc_max_kib: the internal memory limits in KiB, read by the guard from 0.6.1 on; stocare only on
# the NAND receivers, where it comes before confirmat)
hds_reguli_model() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Primul Amiko Viper 4K (V10, masina viper4k, lotul imagine-060-v10): aceeasi functie, plus numele partitiilor
# nucleului si ale sistemului (kernel_name, rootfs_name; la V10 linuxkernel1 si userdata), citite de garda de la 0.6.3,
# dupa partitions= ca in fisierul de reguli. Numai pe viper4k: pe celelalte masini functia de mai sus ramane aceeasi,
# deci si imaginile lor. pregateste-meta-local-060.sh opreste stratul daca cele doua se despart (alt corp decat
# functia de mai sus cu cele trei randuri de aici).
hds_reguli_model:viper4k() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Octagon SF8008 (masina sf8008, lotul imagine-060-sf8008): aceeasi asezare a partitiilor ca la V10 (linuxkernel1 si
# userdata), deci exact corpul functiei viper4k de mai sus. pregateste-meta-local-060.sh opreste stratul daca cele doua
# se despart.
hds_reguli_model:sf8008() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}
# Qviart OG 2S 4K (OGS1712A, 17.12.2026; machine og2s4k): the same partition layout as the SF8008 (linuxkernel1 and
# userdata, the system in userdata/linuxrootfs1, p12/p16; bootargs.bin of og2s4k-partitions-20230710), so exactly the body
# of the sf8008 function.
hds_reguli_model:og2s4k() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}
# Octagon SX88V2 4K DUAL OS si SX988 4K DUAL OS (V19, 14.11.2026): aceeasi asezare a partitiilor ca la SF8008 (linuxkernel1 si
# userdata, sistemul in userdata/linuxrootfs1), alte numere (sx88v2 p12/p16 ca SF8008, sx988 p15/p19), deci exact corpul
# functiei sf8008.
hds_reguli_model:sx88v2() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}
hds_reguli_model:sx988() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Novaler Multibox 4K PRO (MNP, 12.11.2026): aceeasi asezare ca la SF8008 si H9 (linuxkernel1 si userdata, bootargs-ul
# producatorului), deci exact corpul functiei sf8008 de mai sus.
hds_reguli_model:multiboxpro() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Zgemma H9 COMBO si H9 TWIN (MH9, 12.11.2026): aceeasi asezare ca la SF8008 si V10 (linuxkernel1 si userdata, bootargs-ul
# producatorului), deci exact corpul functiei sf8008 de mai sus.
hds_reguli_model:h9combo() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Novaler Multibox 4K SE (MNS, 12.11.2026): aceeasi asezare ca la SF8008, V10 si H9 COMBO (linuxkernel1 si userdata,
# bootargs-ul producatorului), deci exact corpul functiei sf8008.
hds_reguli_model:multiboxse() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Novaler Multibox 4K (ALF, 16.11.2026): aceeasi asezare ca la Multibox 4K SE (linuxkernel1 si userdata, bootargs-ul
# producatorului), deci exact corpul functiei multiboxse.
hds_reguli_model:multibox() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# AB-COM PULSe 4K si PULSe 4K MINI (MPU, 12.11.2026): aceeasi asezare ca la SF8008 si H9 COMBO (linuxkernel1 si userdata,
# bootargs-ul producatorului), deci exact corpul functiei sf8008 de mai sus, pentru fiecare masina.
hds_reguli_model:pulse4k() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}
hds_reguli_model:pulse4kmini() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Zgemma H9 TWIN SE si H9 COMBO SE (MHS, 12.11.2026): aceeasi asezare ca la H9 COMBO, SF8008 si V10 (linuxkernel1 si
# userdata, bootargs-ul producatorului), deci exact corpul functiei sf8008.
hds_reguli_model:h9combose() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Octagon SF8008 MINI 4K (masina sf8008m, lotul imagine-060-sf8008m): aceeasi asezare a partitiilor ca la SF8008 si V10
# (linuxkernel1 si userdata), deci exact corpul functiei viper4k de mai sus. pregateste-meta-local-060.sh opreste
# stratul daca cele doua se despart.
hds_reguli_model:sf8008m() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Uclan Ustym 4K PRO (masina ustym4kpro, lotul ustym4kpro): aceeasi asezare a partitiilor ca la SF8008 (bootargs.bin din
# ustym4kpro-partitions-20220326: aceeasi blkdevparts, root=/dev/mmcblk0p16 rootsubdir=linuxrootfs1, kernel=/dev/mmcblk0p12),
# deci exact corpul functiei sf8008m de mai sus.
hds_reguli_model:ustym4kpro() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Uclan Ustym 4K S2 OTT X (machine ustym4ks2ottx, MDD1912B 19.12.2026): same partition layout as SF8008 and Ustym 4K PRO
# (bootargs.bin of ustym4ks2ottx-partitions-20230217: same blkdevparts, root=/dev/mmcblk0p16 rootsubdir=linuxrootfs1,
# kernel=/dev/mmcblk0p12), so exactly the body of the ustym4kpro function above. MACHINE = MACHINEBUILD here.
hds_reguli_model:ustym4ks2ottx() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# GigaBlue UHD TRIO 4K (masina gbmv200, MACHINEBUILD gbtrio4k, lotul modele-noi-0611): aceeasi asezare a partitiilor ca la
# SF8008 (bootargs.bin din gbtrio4k-partitions-20221111: aceeasi blkdevparts, root=/dev/mmcblk0p16 rootsubdir=linuxrootfs1,
# kernel=/dev/mmcblk0p12), deci exact corpul functiei ustym4kpro de mai sus. Suprascrierea dupa MACHINEBUILD exista pe
# aceasta masina (MACHINEOVERRIDES din gigablue-oem.inc).
hds_reguli_model:gbtrio4k() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# GigaBlue UHD TRIO 4K PRO (masina gbmv200, MACHINEBUILD gbtrio4kpro, GBT0112A): aceeasi asezare a partitiilor ca la
# Trio (bootargs.bin din gbtrio4kpro-partitions-20230110: aceeasi blkdevparts, root=/dev/mmcblk0p16 rootsubdir=linuxrootfs1,
# kernel=/dev/mmcblk0p12), deci exact corpul functiei gbtrio4k de mai sus; model_id= vine din hdsatelit-modele/gbtrio4kpro.
hds_reguli_model:gbtrio4kpro() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

hds_marcaj_model_rootfs() {
	install -d ${IMAGE_ROOTFS}${sysconfdir}
	hds_reguli_model > ${IMAGE_ROOTFS}${sysconfdir}/hdsatelit-model
	chmod 0644 ${IMAGE_ROOTFS}${sysconfdir}/hdsatelit-model
}
ROOTFS_POSTPROCESS_COMMAND += "hds_marcaj_model_rootfs "

# /usr/lib/enigma.info (lotul acelasi-nivel, 01.11.2026): numai NUMELE imaginii, pentru listele de pornire multipla ale
# altor imagini. Unele imagini (Tools/MultiBoot.py, analyzeSlot si _formatSlotName) arata „displaydistro imgversion
# (compiledate)”; fara fisier citeste etc/image-version, cauta creator= si arata „Unknown Creator”. NUMAI cheile de mai
# jos: fara imagedir (pe Amiko Dinobot loadmodules.sh scrie /proc/stb/info/upd_path numai din imagedir=, deci fara el
# nu scrie nimic, ca fara fisier; paza din teste/test_recuperare_hostname.py), fara socfamily.
# ZRO1 (21.11.2026, TODO 20.11 11:35 alfy81, Vu+ Zero 4K): the receiver identity, as the OE-Alliance enigma-info.bb
# writes it: brand='${BRAND_OEM}', model='${MACHINE}', imageversion. OpenMultiBoot 1.3 (oe-alliance/openmultibootmanager,
# OMBList.populateImagesList, until c9417c4 of 03.10.2026) reads model= from <image>/usr/lib/enigma.info and SKIPS every
# installed image whose model differs from the model of the image in flash; without model= ours was None and never
# appeared in its list (nor in its boot menu, same OMBList). Newer builds list it only as "Model unknown".
# displaybrand/displaymodel are the brand and model from the model rules, split exactly like
# Converter/HdsCommon._model_din_reguli (first word = brand), because box_info takes them from here once model= exists:
# the name on screen stays the same as before. A rules name without a space or an empty BRAND_OEM/MACHINE: no identity
# keys at all (the file as before). Pe Octagon oem-info, care l-ar rescrie la pornire, nu intra (BAD_RECOMMENDATIONS mai
# sus); pe V10 nu-l citeste niciun script al producatorului.
# checksum = md5 al randurilor de deasupra, ca la OE-Alliance (MultiBoot.checkChecksum, altfel doar un avertisment).
hds_enigma_info_rootfs() {
	install -d "${IMAGE_ROOTFS}${libdir}"
	f="${IMAGE_ROOTFS}${libdir}/enigma.info"
	printf '%s\n' "distro='hdsatelit'" "displaydistro='HD Satelit'" "imgversion='${DISTRO_VERSION}'" \
		"compiledate='${DATE}'" > "$f"
	hds_nume=$(printf '%s' "${HDS_MODEL_NUME}" | tr -cd 'A-Za-z0-9 ._+()-' | sed -e 's/^ *//' -e 's/ *$//' | cut -c1-60)
	hds_marca="${hds_nume%% *}"
	hds_modelul=$(printf '%s' "${hds_nume#* }" | sed -e 's/^ *//' -e 's/ *$//')
	hds_masina=$(printf '%s' "${MACHINE}" | tr -cd 'A-Za-z0-9_.-')
	hds_oem=$(printf '%s' "${BRAND_OEM}" | tr -cd 'A-Za-z0-9_.-')
	if [ "$hds_nume" != "$hds_marca" ] && [ -n "$hds_marca" ] && [ -n "$hds_modelul" ] && \
			[ -n "$hds_masina" ] && [ "$hds_masina" = "${MACHINE}" ] && [ -n "$hds_oem" ] && [ "$hds_oem" = "${BRAND_OEM}" ]; then
		printf '%s\n' "brand='$hds_oem'" "displaybrand='$hds_marca'" "displaymodel='$hds_modelul'" \
			"imageversion='${DISTRO_VERSION}'" "model='$hds_masina'" >> "$f"
	else
		bbwarn "hdsatelit-image: enigma.info fara model/brand (nume '${HDS_MODEL_NUME}', MACHINE '${MACHINE}', BRAND_OEM '${BRAND_OEM}')"
	fi
	if [ -n "${HDS_ENIGMA_INFO_MACHINEBUILD}" ]; then
		printf "machinebuild='%s'\n" "${HDS_ENIGMA_INFO_MACHINEBUILD}" >> "$f"
	fi
	printf 'checksum=%s\n' "$(md5sum < "$f" | cut -d' ' -f1)" >> "$f"
	chmod 0644 "$f"
	if grep -q '^imagedir' "$f"; then
		bbfatal "hdsatelit-image: enigma.info nu are voie sa aiba imagedir (ar schimba upd_path pe Dinobot)"
	fi
}
hds_enigma_info_rootfs[vardepsexclude] += "DATE"
# GT Media gtcombo (14.12.2026): do_gtcombo_emmc din clasa BSP (gtcombo-images.bbclass) opreste imaginea eMMC daca
# slots/linuxrootfs1/usr/lib/enigma.info nu are machinebuild=gtcombo. Cheia se pune numai pe aceasta masina (pe celelalte
# fisierul ramane ca inainte); postinst-ul enigma2-hdsatelit pastreaza cheile pe care nu le stie.
HDS_ENIGMA_INFO_MACHINEBUILD ?= ""
HDS_ENIGMA_INFO_MACHINEBUILD:gtcombo = "${MACHINEBUILD}"
ROOTFS_POSTPROCESS_COMMAND += "hds_enigma_info_rootfs "

# Data constructiei pe fisierele din care listele de pornire multipla ale altor imagini scot data (papuga, Satedu
# t=32518 #190354, 08.11.2026: „W bootmenu data wydania to 2018-03-09”). reproducible_final_image_task (image.bbclass,
# IMAGE_PREPROCESS_COMMAND:append) pune pe TOATE fisierele REPRODUCIBLE_TIMESTAMP_ROOTFS, implicit 1520598896 =
# 2018-03-09 12:34:56 UTC. Listele care nu citesc enigma.info (sau citesc o forma veche a lui) iau data cea mai noua dintre
# usr/bin/enigma2, var/lib/opkg/status si usr/share/bootlogo.mvi (mtime), deci aratau 2018-03-09. Numai cele trei fisiere
# primesc data din compiledate (aceeasi zi ca enigma.info si imagebuild din /etc/image-version); restul ramane
# reproductibil. Ruleaza dupa reproducible_final_image_task (acelasi :append, citit dupa inherit image).
hds_data_fisiere_imagine() {
	z="${DATE}"
	data="$(echo "$z" | cut -c1-4)-$(echo "$z" | cut -c5-6)-$(echo "$z" | cut -c7-8) 12:00:00 UTC"
	for f in ${bindir}/enigma2 ${localstatedir}/lib/opkg/status ${datadir}/bootlogo.mvi; do
		[ -e "${IMAGE_ROOTFS}$f" ] || [ -L "${IMAGE_ROOTFS}$f" ] || continue
		touch -h -d "$data" "${IMAGE_ROOTFS}$f"
	done
	bbnote "hds_data_fisiere_imagine: enigma2, opkg/status, bootlogo.mvi cu data $data"
}
hds_data_fisiere_imagine[vardepsexclude] += "DATE"
IMAGE_PREPROCESS_COMMAND:append = " hds_data_fisiere_imagine "

# PYC1412A (14.12.2026, Eduard 20:32: „sa fie compilat cat mai mult din imagine”): niciun modul Python nu se compileaza pe
# receptor. reproducible_final_image_task (mai sus) pune pe toate fisierele 2018-03-09, iar .pyc-urile pachetelor (langa
# sursa, peticul OE-A use-legacy-path-for-pycs) poarta data sursei din pachet: in 0.8.1 canar 1368 din 1386 de module
# enigma2 se compilau din sursa la primul import pe receptor, iar 18 (HdsTunerRetea, HdsRuteVechi) n-aveau .pyc.
# files/hds-pyc-imagine.py da fiecarui X.pyc din usr/lib/enigma2/python si usr/lib/python3.* antetul potrivit sursei asa cum
# intra in imagine (data si marimea din radacina, dupa reproducible_final_image_task; bytecode-ul pachetului ramane, inclusiv
# cel fara coloane sau compactat) si compileaza ce lipseste; apoi --verifica opreste constructia daca ramane vreo sursa care
# s-ar compila la import. Validarea ramane dupa data (nu UNCHECKED_HASH): o sursa inlocuita pe receptor (tema straina cu
# --force-overwrite peste un Converter al imaginii, petic de asistenta) se recompileaza singura, ca pana acum. Ruleaza dupa
# reproducible_final_image_task si hds_data_fisiere_imagine (ordinea din log.do_image) si inaintea copiei sistemului.
HDS_PYC_IMAGINE_TOOL := "${THISDIR}/files/hds-pyc-imagine.py"
do_image[file-checksums] += "${HDS_PYC_IMAGINE_TOOL}:True"
do_image[depends] += "python3-native:do_populate_sysroot"
# RBX2212A (22.12.2026): mkfs.ext4 (SD card images, recovery disk.img) brings every file newer than SOURCE_DATE_EPOCH (2011-04-05) down to it,
# after the .pyc headers got the 2018-03-09 of the sources: at the first start from ext4 all the 1510 enigma2 modules were compiled again.
# The sources take SOURCE_DATE_EPOCH before the headers are made, so the date is the same in ext4, UBIFS and rootfs.tar.bz2. Not through
# REPRODUCIBLE_TIMESTAMP_ROOTFS: that one also gives /etc/timestamp (the clock at the first start) and the Installed-Time of opkg.
hds_data_surse_python() {
	find ${IMAGE_ROOTFS}${libdir}/enigma2/python ${IMAGE_ROOTFS}${libdir}/python3* -name '*.py' -type f -print0 | xargs -0 -r touch -d @${SOURCE_DATE_EPOCH}
}
IMAGE_PREPROCESS_COMMAND:append = " hds_data_surse_python "
IMAGE_PREPROCESS_COMMAND:append = " hds_pyc_imagine "
python hds_pyc_imagine () {
    import subprocess
    py = d.getVar('STAGING_BINDIR_NATIVE') + '/python3-native/python3'
    extra = ['-X', 'no_debug_ranges'] if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else []
    unealta = d.getVar('HDS_PYC_IMAGINE_TOOL')
    rad = d.getVar('IMAGE_ROOTFS')
    iesire = subprocess.run([py, '-W', 'ignore'] + extra + [unealta, rad, d.getVar('PYTHON_BASEVERSION')],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    bb.note(iesire.stdout)
    if iesire.returncode:
        bb.fatal('hds-pyc-imagine: %s' % iesire.stdout[-2000:])
    iesire = subprocess.run([py, '-W', 'ignore', unealta, rad, '--verifica'],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    bb.note(iesire.stdout)
    if iesire.returncode:
        bb.fatal('hds-pyc-imagine: raman surse Python care s-ar compila pe receptor:\n%s' % iesire.stdout[-2000:])
}

# MOD2212A (22.12.2026): the same check on the FINISHED archives. --verifica above sees the root folder, before the partitions are made; mke2fs then wrote
# SOURCE_DATE_EPOCH on every file of the ext4 (card images of the TV boxes, disk.img of the recovery archives) and all the modules were compiled at the first
# start from them. files/hds-pyc-ext4.py takes the Python folders out of each ext4 with their dates; archives with tar, UBI or JFFS2 are passed over.
HDS_PYC_EXT4_TOOL := "${THISDIR}/files/hds-pyc-ext4.py"
do_image_complete[file-checksums] += "${HDS_PYC_EXT4_TOOL}:True ${HDS_PYC_IMAGINE_TOOL}:True"
do_image_complete[depends] += "python3-native:do_populate_sysroot e2fsprogs-native:do_populate_sysroot"
do_image_complete[postfuncs] += "hds_pyc_finit"
python hds_pyc_finit () {
    import glob, subprocess
    nume = d.getVar('IMAGE_NAME')
    fisiere = sorted(glob.glob(d.getVar('DEPLOY_DIR_IMAGE') + '/' + nume + '*.zip')) + sorted(
        f for t in ('zip', 'wic', 'ext4') for f in glob.glob(d.getVar('IMGDEPLOYDIR') + '/' + nume + '*.' + t))
    if not fisiere:
        return
    iesire = subprocess.run([d.getVar('STAGING_BINDIR_NATIVE') + '/python3-native/python3', '-W', 'ignore', d.getVar('HDS_PYC_EXT4_TOOL')] + fisiere,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, env=dict(os.environ, T=d.getVar('T')))
    bb.note(iesire.stdout)
    if iesire.returncode:
        bb.fatal('hds-pyc-ext4: Python modules that the receiver would compile at its first start:\n%s' % iesire.stdout[-2000:])
}

# Runs at the end of IMAGE_CMD of the machine's image type, after the machine code has closed the zip and removed
# ${IMAGEDIR}: the sums are taken from the files inside the zip (what gets written), then the marker is added to it.
# The type is dinobotemmcmultiboot on u57 (V20, V30) and dinobotemmc on u571 (V40); both make the same
# ${IMAGE_NAME}_mmc.zip with ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion}. Without the second line the V40 zip
# would come out without the marker and the update from the menu would refuse it, with no error at build time.
HDS_MARCAJ_ZIP = "${IMAGE_NAME}_mmc.zip"
hds_marcaj_model_zip() {
	zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
	dosar="${WORKDIR}/hds-marcaj-model"
	gol=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
	[ -f "$zip_imagine" ] || bbfatal "paza de model: lipseste $zip_imagine"
	for f in ${KERNEL_FILE} ${ROOTFS_FILE} imageversion; do
		unzip -l "$zip_imagine" "${IMAGEDIR}/$f" > /dev/null || bbfatal "paza de model: lipseste ${IMAGEDIR}/$f din zip"
	done
	kernel_sha=$(unzip -p "$zip_imagine" "${IMAGEDIR}/${KERNEL_FILE}" | sha256sum | cut -d' ' -f1)
	rootfs_sha=$(unzip -p "$zip_imagine" "${IMAGEDIR}/${ROOTFS_FILE}" | sha256sum | cut -d' ' -f1)
	versiune=$(unzip -p "$zip_imagine" "${IMAGEDIR}/imageversion" | head -n 1 | tr -cd 'A-Za-z0-9_.+-')
	[ -n "$kernel_sha" ] && [ "$kernel_sha" != "$gol" ] || bbfatal "paza de model: ${KERNEL_FILE} din zip e gol"
	[ -n "$rootfs_sha" ] && [ "$rootfs_sha" != "$gol" ] || bbfatal "paza de model: ${ROOTFS_FILE} din zip e gol"
	[ -n "$versiune" ] || bbfatal "paza de model: imageversion din zip e gol"
	rm -rf "$dosar"
	mkdir -p "$dosar/${IMAGEDIR}"
	hds_reguli_model > "$dosar/${IMAGEDIR}/hdsatelit-model"
	printf '%s\n' "imageversion=$versiune" "kernel_sha256=$kernel_sha" "rootfs_sha256=$rootfs_sha" \
		>> "$dosar/${IMAGEDIR}/hdsatelit-model"
	(cd "$dosar" && zip -q -X "$zip_imagine" "${IMAGEDIR}/hdsatelit-model") || bbfatal "paza de model: marcajul nu a intrat in zip"
	unzip -p "$zip_imagine" "${IMAGEDIR}/hdsatelit-model" | cmp -s - "$dosar/${IMAGEDIR}/hdsatelit-model" || \
		bbfatal "paza de model: marcajul din zip difera de cel scris"
	bbnote "paza de model: ${IMAGEDIR}/hdsatelit-model in $zip_imagine (kernel $kernel_sha, rootfs $rootfs_sha)"
}
IMAGE_CMD:dinobotemmcmultiboot:append = " hds_marcaj_model_zip; "
IMAGE_CMD:dinobotemmc:append = " hds_marcaj_model_zip; "
# V40: zip actualizeaza arhiva existenta si pastreaza dosarele unei ambalari
# anterioare. Generatorul BSP trebuie sa porneasca o arhiva noua, apoi adauga
# numai payloadul curent si marcajul. Recuperarea si fisierele de boot raman
# in sarcina BSP; aici se elimina exclusiv zip-ul de actualizare al acestui lot.
hds_v40_arhiva_noua() {
	[ "${MACHINE}:${MACHINEBUILD}" = "u571:viper4kv40" ] || return 0
	rm -f "${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_mmc.zip"
}
IMAGE_CMD:dinobotemmc:prepend = " hds_v40_arhiva_noua; "
# Primul Amiko Viper 4K (V10, masina viper4k, lotul imagine-060-v10): tipul de imagine al masinii e amikoemmc
# (meta-amiko, amiko-emmc_image.bbclass si IMAGE_CMD:amikoemmc:append din amiko-hisi.inc), care face acelasi
# ${IMAGE_NAME}_mmc.zip cu ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion} (si, in plus, *_recovery_emmc.zip cu
# usb_update.bin, pe care nu-l atingem); fara randul acesta zip-ul V10 ar iesi fara marcaj.
IMAGE_CMD:amikoemmc:append = " hds_marcaj_model_zip; "
# Octagon SF8008 (masina sf8008, lotul imagine-060-sf8008): tipul de imagine al masinii e octagonemmc (meta-octagon,
# octagon-emmc_image.bbclass si IMAGE_CMD:octagonemmc:append din octagon-hisi.inc), acelasi zip ${IMAGE_NAME}_mmc.zip
# cu ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion} plus *_recovery_emmc.zip; fara randul acesta zip-ul ar iesi
# fara marcaj.
IMAGE_CMD:octagonemmc:append = " hds_marcaj_model_zip; "
# Qviart OG 2S 4K (OGS1712A): the machine image type is qviartemmc2 (meta-qviart, qviart-emmc2_image.bbclass and
# IMAGE_CMD:qviartemmc2:append of qviart-hisi.inc, the same body as octagonemmc): the same ${IMAGE_NAME}_mmc.zip with
# ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion} plus *_recovery_emmc.zip; without this row the zip has no mark.
IMAGE_CMD:qviartemmc2:append = " hds_marcaj_model_zip; "
# Uclan Ustym 4K PRO (masina ustym4kpro, lotul ustym4kpro): tipul de imagine al masinii e uclanemmc (meta-uclan,
# uclan-emmc_image.bbclass si IMAGE_CMD:uclanemmc:append din uclan-hisi.inc, acelasi corp ca octagonemmc), acelasi zip
# ${IMAGE_NAME}_mmc.zip cu ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion} plus *_recovery_emmc.zip.
IMAGE_CMD:uclanemmc:append = " hds_marcaj_model_zip; "
# GigaBlue UHD TRIO 4K (masina gbmv200, MACHINEBUILD gbtrio4k, lotul modele-noi-0611): tipul de imagine al masinii e
# gigablueemmc (meta-gigablue, gigablue-emmc_image.bbclass si IMAGE_CMD:gigablueemmc:append din gigablue-mv200.inc, acelasi
# fel ca octagonemmc: mkupdate cu emmc_partitions.xml), acelasi zip ${IMAGE_NAME}_mmc.zip cu
# ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion} plus *_recovery_emmc.zip.
IMAGE_CMD:gigablueemmc:append = " hds_marcaj_model_zip; "
# Vu+ Solo 4K, Uno 4K SE, Duo 4K (lotul vuplus4k): masina face ${IMAGE_NAME}_usb.zip cu ${IMAGEDIR}/{kernel_auto.bin,
# rootfs.tar.bz2,imageversion,initrd_auto.bin,...} in IMAGE_CMD:tar:prepend (vusolo4k.conf), adica inainte de comanda tar
# a lui image_types.bbclass, care se termina cu „|| [ $? -eq 1 ]”: de aceea randul incepe cu „;”. Numai pe masinile
# acestea (tar e si la alte tipuri de imagine).
HDS_MARCAJ_ZIP:vusolo4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuuno4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuultimo4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuuno4kse = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuzero4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuduo4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuduo4kse = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:vuduo4klite = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:gbquad4kpro = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:gbx34k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:osmio4kplus = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:osmini4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:osmio4k = "${IMAGE_NAME}_usb.zip"
# Sigla incarcatorului Vu+: vuplus.inc pune trasatura bootsplash, iar IMAGE_CMD:tar:prepend al masinii copiaza
# ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin (BOOTLOGO_FILENAME) in dosarul de pe stick ca splash_auto.bin. Fisierul il face
# sigla distributiei (reteta ei de sigla, do_deploy, splash480.bmp pe Vu+); hdsatelit-bootlogo nu o face, iar
# prima constructie Solo 4K a cazut acolo (06.11, 12:04). Al nostru: files/hds-splash-vuplus.bmp, BMP Windows 3.x de
# 720 x 480 x 24, aceeasi forma si marime (1036854 o) ca splash480.bmp, facut din backdrop.mvi (sigla HD Satelit) cu
# ffmpeg -f mpegvideo -i backdrop.mvi -frames:v 1 -vf scale=720:480 -pix_fmt bgr24. Prepend-ul retetei se pune inaintea
# celui al masinii (masina se citeste prima), deci fisierul exista cand il copiaza masina.
HDS_SPLASH_VUPLUS := "${THISDIR}/files/hds-splash-vuplus.bmp"
IMAGE_CMD:tar:prepend:vusolo4k = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:prepend:vuuno4k = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:prepend:vuultimo4k = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:prepend:vuuno4kse = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:prepend:vuzero4k = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:prepend:vuduo4k = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:prepend:vuduo4kse = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:tar:append:vusolo4k = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:vuuno4k = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:vuultimo4k = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:vuuno4kse = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:vuzero4k = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:vuduo4k = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:vuduo4kse = "; hds_marcaj_model_zip; "
# Vu+ Duo 4K Lite (VU1, 12.11.2026): IMAGE_CMD:tar:prepend din meta-vuplusde/conf/machine/include/vuplus.inc copiaza
# sigla din ${DEPLOY_DIR_IMAGE}/splash.bin (BOOTLOGO_FILENAME, alt nume decat la celelalte Vu+ 4K): a noastra,
# files/hds-splash-vuduo4klite.bmp, BMP Windows 3.x 720 x 540 x 24 (1166454 o, ca splash_auto.bin al imaginii
# oficiale VU+), facuta din hds-splash-vuplus.bmp. Acelasi prepend pune pe stick si boot.bin (incarcatorul),
# gpt.bin (tabela de partitii) si rescue.bin, din vuplus-initrd-cfe-vuduo4klite; imaginea obisnuita VU+ NU le are
# (numai imaginea FACTORY), deci le scoatem din zip inainte de marcaj. initrd.bin ramane: e acelasi fisier ca
# initrd_vu.bin din arhiva VU+ (sha256 ede431d8, STADIU-VU1-CI-UNICABLE-DUO4KLITE.md).
HDS_SPLASH_VUDUO4KLITE := "${THISDIR}/files/hds-splash-vuduo4klite.bmp"
IMAGE_CMD:tar:prepend:vuduo4klite = "install -m 0644 ${HDS_SPLASH_VUDUO4KLITE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:tar:append:vuduo4klite = "; zip -d ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_usb.zip ${IMAGEDIR}/boot.bin ${IMAGEDIR}/gpt.bin ${IMAGEDIR}/rescue.bin; hds_marcaj_model_zip; "
# GigaBlue UHD Quad 4K Pro (ALFA, 12.11.2026): IMAGE_CMD:tar:prepend din meta-gigablue/conf/machine/include/gigablue-arm.inc
# face ${IMAGE_NAME}_usb.zip cu ${IMAGEDIR}/{kernel.bin,rootfs.tar.bz2,imageversion,splash.bin,boot.bin,gpt.bin,rescue.bin,
# bolt_20250625.bin} (incarcatorul, tabela si salvarea vin din gigablue-initrd-cfe-gbquad4kpro, ale producatorului pentru
# aceasta placa) si sterge apoi *.manifest din deploy. Spre deosebire de Lite (placa GigaBlue cu imaginea VU+, unde VU+ pune
# fisierele de pornire numai in imaginea FACTORY), aici arhiva ramane ca in OE-Alliance: pe GigaBlue ARM ele sunt in orice
# imagine de stick. Sigla incarcatorului (BOOTLOGO_FILENAME splash.bin): a noastra, files/hds-splash-gigablue.bmp, BMP
# Windows 3.x 720 x 576 x 24 (1244214 o, forma siglelor GigaBlue), din profilul alfa 0.7.1 (8d02d6da5).
HDS_SPLASH_GIGABLUE := "${THISDIR}/files/hds-splash-gigablue.bmp"
# SPL6 (orion_bilo, LinuxSat comment7490, 22.11.2026): pe Quad 4K Pro sigla umple tot cadrul de 720 x 576 (aceeasi forma si
# marime, 1244214 o, ca toate siglele gb7252 din OE-Alliance; o rezolutie mai mare nu are nicio sigla gb7252 cunoscuta), nu
# ecranul 16:9 micsorat la 720 x 405 cu benzi negre: files/hds-splash-gbquad4kpro.bmp din reteta siglelor, facut din
# ecranul de pornire implicit (grila, ca backdrop.mvi) cu receptor/imagine-hdsatelit/ecran-pornire/fa-splash-gbquad4kpro.py,
# micsorat anamorfic (pentru un incarcator care intinde cadrul pe televizorul lat; nevazut inca pe un Quad 4K Pro).
# Celelalte modele raman pe hds-splash-gigablue.bmp.
HDS_SPLASH_GBQUAD4KPRO := "${THISDIR}/../hdsatelit-bootlogo/files/hds-splash-gbquad4kpro.bmp"
IMAGE_CMD:tar:prepend:gbquad4kpro = "install -m 0644 ${HDS_SPLASH_GBQUAD4KPRO} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:tar:append:gbquad4kpro = "; hds_marcaj_model_zip; "
# GigaBlue UHD X3 4K (MGX, 12.11.2026): acelasi IMAGE_CMD:tar:prepend din gigablue-arm.inc, deci acelasi zip _usb.zip cu
# gigablue/x34k/{kernel.bin,rootfs.tar.bz2,imageversion,splash.bin,boot.bin,gpt.bin,rescue.bin} (fara bolt_*.bin: masina
# gb72604 nu are trasatura bolt), ca arhivele OE-Alliance publice pentru gbx34k; sigla noastra, ca la Quad 4K Pro
IMAGE_CMD:tar:prepend:gbx34k = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:tar:append:gbx34k = "; hds_marcaj_model_zip; "
# AX HD51 (masina hd51): IMAGE_CMD:hdemmc:append din gfutures-arm.inc face ${IMAGE_NAME}_multi.zip cu
# ${IMAGEDIR}/{imageversion,kernel.bin,rootfs.tar.bz2} (si _recovery_emmc.zip cu disk.img, pe care nu-l atingem).
HDS_MARCAJ_ZIP:hd51 = "${IMAGE_NAME}_multi.zip"
# Axas E4HD Ultra 4K (MDA1912B, 19.12.2026; machine 8100s): IMAGE_CMD:ceryonemmc:append from ceryon-arm.inc makes
# ${IMAGE_NAME}_recovery_emmc.zip (disk.img and lcdflashing.bmp, not touched, never published) and ${IMAGE_NAME}_usb.zip with
# ${IMAGEDIR}/{imageversion,kernel.bin,rootfs.tar.bz2}, then removes the folder; the recipe line comes after the machine one,
# so the marker goes into the closed zip. ceryonemmc exists only in meta-ceryon. The machine copies
# ${DEPLOY_DIR_IMAGE}/lcdwarning220.bin (lcd220 feature), which only ceryon-lcd do_deploy makes: the image waits for it.
HDS_MARCAJ_ZIP:e4hdultra = "${IMAGE_NAME}_usb.zip"
IMAGE_CMD:ceryonemmc:append = " hds_marcaj_model_zip; "
do_image_ceryonemmc[depends] += "ceryon-lcd:do_deploy"
# Dreambox DM900 si DM920 (MDM dm900 marcaj): zip-ul _mmc.zip (HDS_MARCAJ_ZIP implicit) il inchide IMAGE_CMD:tar:prepend al
# masinii, inainte de comanda tar a lui image_types.bbclass, ca pe Vu+: deci marcajul vine in IMAGE_CMD:tar:append, FARA punct
# si virgula in fata (DM9, 16.11.2026): dm900.conf si dm920.conf au deja IMAGE_CMD:tar:append = " ; cd ${DEPLOY_DIR_IMAGE}; ...
# rm -f .manifest; ", terminat cu punct si virgula, iar append-ul pe masina vine dupa el; cu inca unul in fata comanda avea doua
# la rand, eroare de sintaxa in do_image_tar.
IMAGE_CMD:tar:append:dm900 = " hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:dreamone = " hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:dreamtwo = " hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:dm920 = " hds_marcaj_model_zip; "
# Dreambox DM820 (ION1, 22.11.2026, NEPROBAT: inainte de prima constructie `bitbake -e hdsatelit-image` pe dm820):
# dm820.conf (dreambox-mips32el, nucleul 3.4) nu face zip in IMAGE_CMD:tar, ci in CONVERSION_CMD:bz2:append: muta
# rootfs.tar.bz2, imageversion si kernel.bin in ${IMAGEDIR}/, face ${IMAGE_NAME}_flash.zip si sterge dosarul; marcajul vine
# dupa el, in acelasi rand. Dosarul din zip e al masinii (dm820/), ca la DM900.
IMAGEDIR:dm820 = "dm820"
HDS_MARCAJ_ZIP:dm820 = "${IMAGE_NAME}_flash.zip"
CONVERSION_CMD:bz2:append:dm820 = " hds_marcaj_model_zip; "
# Galaxy Innovations ET11000 (ETX0412A, 04.12.2026; masina et1x000 din meta-xtrend): ce tine numai de masina (pachetele inchise ale
# portii vendor, WireGuard, dosarul arhivei si marcajul) sta in recipes-local/images/hds-xtrend-<masina>.inc; pe celelalte
# masini fisierul nu exista si include nu face nimic. Randul sta langa marcajele arhivelor, departe de locurile in care adauga
# ramurile celorlalte modele (langa HDS_VENDOR_PACHETE_INCHISE si la coada fisierului), ca unirile sa nu dea conflict.
include recipes-local/images/hds-xtrend-${MACHINE}.inc
IMAGE_CMD:hdemmc:append = " hds_marcaj_model_zip; "
# Zgemma H17 COMBO (MH7): IMAGE_CMD:airdigitalemmc:append din airdigital-arm.inc (meta-airdigital) face
# ${IMAGE_NAME}_recovery_emmc.zip (disk.img, nu-l atingem) si ${IMAGE_NAME}_multi.zip cu ${IMAGEDIR}/{imageversion,
# kernel.bin,rootfs.tar.bz2}, apoi sterge dosarul; randul retetei vine dupa al masinii, deci marcajul intra in zip-ul inchis.
HDS_MARCAJ_ZIP:zgemmah17combo = "${IMAGE_NAME}_multi.zip"
HDS_MARCAJ_ZIP:zgemmah17twin = "${IMAGE_NAME}_multi.zip"
IMAGE_CMD:airdigitalemmc:append = " hds_marcaj_model_zip; "
# Zgemma H9 COMBO si H9 TWIN (MH9): IMAGE_CMD:zgemmafastboot8gb:append din airdigital-emmc.inc (meta-airdigital) face
# ${IMAGE_NAME}_recovery_emmc.zip (al producatorului, nu-l atingem) si ${IMAGE_NAME}_multi.zip cu
# ${IMAGEDIR}/{uImage,rootfs.tar.bz2,imageversion}; randul retetei vine dupa al masinii, deci marcajul intra in zip-ul inchis.
HDS_MARCAJ_ZIP:h9combo = "${IMAGE_NAME}_multi.zip"
# Novaler Multibox 4K SE (MNS): IMAGE_CMD:maxytecfastboot8gb:append din maxytec-hisil-3798mv200.inc (meta-maxytec) face
# ${IMAGE_NAME}_recovery_emmc.zip (al producatorului, nu-l atingem) si ${IMAGE_NAME}_multi.zip cu
# ${IMAGEDIR}/{uImage,rootfs.tar.bz2,imageversion}; marcajul il pune randul comun IMAGE_CMD:maxytecfastboot8gb:append.
HDS_MARCAJ_ZIP:multiboxse = "${IMAGE_NAME}_multi.zip"
# Novaler Multibox 4K (ALF): acelasi ${IMAGE_NAME}_multi.zip cu ${IMAGEDIR}/{uImage,rootfs.tar.bz2,imageversion} ca la SE.
HDS_MARCAJ_ZIP:multibox = "${IMAGE_NAME}_multi.zip"
# Zgemma H9 TWIN SE si H9 COMBO SE (MHS): aceeasi ${IMAGE_NAME}_multi.zip din airdigital-emmc.inc
HDS_MARCAJ_ZIP:h9combose = "${IMAGE_NAME}_multi.zip"
# VAL2712A (27.12.2026): the archives of the Zgemma H9 have <dir>/uImage, the name that the stick menu of the maker looks for. A receiver with 0.8.0 takes the new image from the
# internet only from an archive that has kernel.bin ("arhiva nu are pachetul"; the repair, 291674fe0, came after their 0.8.0, dad40e19f4), so the same kernel is in it under that name too.
# The image itself is the same; 7 MB more to download. teste/test_val2712a_imagine_online_baza082.py runs that way on the code of 0.8.0. The PULSe have uImage too and do not need it:
# their 0.8.0 (e9be9f5688) already takes that name, proved by the same test on their archives.
hds_nucleu_si_kernel_bin() {
	zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
	dosar="${WORKDIR}/hds-kernel-bin"
	rm -rf "$dosar"
	mkdir -p "$dosar/${IMAGEDIR}"
	unzip -p "$zip_imagine" "${IMAGEDIR}/${KERNEL_FILE}" > "$dosar/${IMAGEDIR}/kernel.bin"
	[ -s "$dosar/${IMAGEDIR}/kernel.bin" ] || bbfatal "kernel.bin: ${IMAGEDIR}/${KERNEL_FILE} is not in $zip_imagine"
	(cd "$dosar" && zip -q -X "$zip_imagine" "${IMAGEDIR}/kernel.bin") || bbfatal "kernel.bin did not enter $zip_imagine"
	unzip -p "$zip_imagine" "${IMAGEDIR}/kernel.bin" | cmp -s - "$dosar/${IMAGEDIR}/kernel.bin" || bbfatal "kernel.bin in the archive differs"
}
HDS_SI_KERNEL_BIN = ""
HDS_SI_KERNEL_BIN:h9combo = "hds_nucleu_si_kernel_bin;"
HDS_SI_KERNEL_BIN:h9combose = "hds_nucleu_si_kernel_bin;"
HDS_SI_KERNEL_BIN:h9se = "hds_nucleu_si_kernel_bin;"
IMAGE_CMD:zgemmafastboot8gb:append = " ${HDS_SI_KERNEL_BIN} hds_marcaj_model_zip; "
# Novaler Multibox 4K PRO (MNP): IMAGE_CMD:maxytecfastboot8gb:append din maxytec-hisil-3798mv200.inc (meta-maxytec) face
# ${IMAGE_NAME}_recovery_emmc.zip (al producatorului, nu-l atingem) si ${IMAGE_NAME}_multi.zip cu
# ${IMAGEDIR}/{uImage,rootfs.tar.bz2,imageversion}; randul retetei vine dupa al masinii, deci marcajul intra in zip-ul inchis.
HDS_MARCAJ_ZIP:multiboxpro = "${IMAGE_NAME}_multi.zip"
# Familia maxytec (Novaler Multibox 4K PRO, 4K SE si 4K): randul comun, o singura data
IMAGE_CMD:maxytecfastboot8gb:append = " hds_marcaj_model_zip; "
# AB-COM PULSe 4K si PULSe 4K MINI (MPU): IMAGE_CMD:abfastboot8gb:append din abcom-hisil-3798mv200.inc (meta-abcom) face
# ${IMAGE_NAME}_recovery_emmc.zip (al producatorului, nu-l atingem) si ${IMAGE_NAME}_mmc.zip cu
# ${IMAGEDIR}/{uImage,rootfs.tar.bz2,imageversion}; randul retetei vine dupa al masinii, deci marcajul intra in zip-ul inchis.
IMAGE_CMD:abfastboot8gb:append = " hds_marcaj_model_zip; "
# Edision OS mio 4K+, OS mini 4K, OS mio 4K (MED, 13.11.2026): tipul de imagine al masinii e emmcimg
# (meta-edision/classes/osmio4k-emmcimg.bbclass; IMAGE_CMD:emmcimg:append din edision-arm.inc face
# ${IMAGE_NAME}_recovery_emmc.zip, pe care nu-l atingem, si ${IMAGE_NAME}_usb.zip cu ${IMAGEDIR}/{kernel.bin,
# rootfs.tar.bz2,imageversion}, apoi sterge dosarul); randul retetei vine dupa al masinii, deci marcajul intra in
# zip-ul inchis. emmcimg exista numai in meta-edision. splash.bin il copiaza masina numai in arhiva de recuperare;
# trebuie sa existe in deploy, altfel comanda cade: sigla noastra, ca la GigaBlue.
IMAGE_CMD:emmcimg:prepend:osmio4kplus = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:emmcimg:prepend:osmini4k = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:emmcimg:prepend:osmio4k = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:emmcimg:append = " hds_marcaj_model_zip; "

# Receptoarele cu memorie interna mica (NAND de 256 MB; HDS_MASINI_FLASH_MIC si suprascrierea hdsflashmic din
# conf/distro/hdsatelit.conf; lotul mips-solose, 06.11.2026). Hotararea lui Eduard (06.11.2026 07:52-07:57): imaginea
# trebuie sa incapa INSTALATA in 256 MB, cu loc pentru setari si canale; ce nu e strict necesar sta in feedul imaginii si
# se instaleaza la cerere. NUMAI pe aceste masini; pe eMMC nimic din ce urmeaza nu se aplica.
# - Vu+ Solo SE: tipul de imagine al masinii e ubi (vusolose.conf, IMAGE_CMD:ubi:append): pune in ${IMAGEDIR}
#   (vuplus/solose) root_cfe_auto.bin, kernel_cfe_auto.bin, initrd_cfe_auto.bin, splash_cfe_auto.bin, imageversion si
#   force.update, inchide ${IMAGE_NAME}_usb.zip si sterge dosarul; randul de aici vine dupa al masinii (stratul masinii
#   se citeste inainte de reteta), deci marcajul intra in zip-ul inchis, ca pe eMMC.
# - zip-ul: vusolose.conf il face ${IMAGE_NAME}_usb.zip (ca masinile Vu+ 4K de mai sus); marcajul si paza marimii
#   il cauta in HDS_MARCAJ_ZIP.
HDS_MARCAJ_ZIP:vusolose = "${IMAGE_NAME}_usb.zip"
# Zgemma Star S (MSS): IMAGE_CMD:ubi:append din airdigital-mipsel.inc face ${IMAGE_NAME}_usb.zip cu zgemma/sh1 (kernel.bin =
# vmlinux gzip, rootfs.bin = UBI, splash.bin, imageversion, noforce) si sterge apoi dosarul; randul nostru vine dupa
HDS_MARCAJ_ZIP:sh1 = "${IMAGE_NAME}_usb.zip"
# Vu+ Solo2: vusolo2.conf face acelasi ${IMAGE_NAME}_usb.zip, cu reboot.update in loc de force.update
HDS_MARCAJ_ZIP:vusolo2 = "${IMAGE_NAME}_usb.zip"
# Vu+ Duo2: vuduo2.conf face acelasi ${IMAGE_NAME}_usb.zip, cu reboot.update (ca Solo2)
HDS_MARCAJ_ZIP:vuduo2 = "${IMAGE_NAME}_usb.zip"
# Vu+ Zero: vuzero.conf face acelasi ${IMAGE_NAME}_usb.zip, cu force.update (ca Solo SE)
HDS_MARCAJ_ZIP:vuzero = "${IMAGE_NAME}_usb.zip"
# Formuler F1 (MDC1912B): IMAGE_CMD:ubi:append of formuler.inc makes ${IMAGE_NAME}_usb.zip with formuler1/{kernel.bin (vmlinux
# gzip), rootfs.bin (UBI), imageversion, noforce} and removes the folder; our row comes after it
HDS_MARCAJ_ZIP:formuler1 = "${IMAGE_NAME}_usb.zip"
# Hitube 4K / Combo (u55, HTB1912A): IMAGE_CMD:ubi:append of dinobot-ubi.inc makes ${IMAGE_NAME}_usb.zip with dinobot/u55
# (uImage + rootfs.bin = UBI) and removes the folder; our line comes after it, as on Solo SE
HDS_MARCAJ_ZIP:u55 = "${IMAGE_NAME}_usb.zip"
IMAGE_CMD:ubi:append = " hds_marcaj_model_zip; hds_paza_marime_flash_mic; "
# Hitube 4K / Combo (u55): the kernel partition (mtd10) has 8 MiB (kernel_kib=8192 of the guard, the 0.8.0 built from our
# source runs with it), against 32 MiB on u57; a uImage bigger than the partition would not fit when written, so the
# build stops before such a zip exists (V20 0.8.1: kernel.bin 7.2 MB).
IMAGE_CMD:ubi:append:u55 = " hds_paza_nucleu_partitie; "
hds_paza_nucleu_partitie() {
	zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
	octeti=$(unzip -l "$zip_imagine" "${IMAGEDIR}/${KERNEL_FILE}" | awk -v f="${IMAGEDIR}/${KERNEL_FILE}" '$4 == f { print $1 }')
	[ -n "$octeti" ] || bbfatal "kernel size guard: ${IMAGEDIR}/${KERNEL_FILE} not found in $zip_imagine"
	limita=$(expr "${HDS_MODEL_KERNEL_KIB}" \* 1024)
	[ "$octeti" -le "$limita" ] || bbfatal "kernel size guard: ${KERNEL_FILE} has $octeti bytes, the partition ${MTD_KERNEL} has $limita"
	bbnote "kernel size guard: ${KERNEL_FILE} has $octeti bytes (partition ${MTD_KERNEL}: $limita)"
}
# - sigla incarcatorului CFE: vuplus.inc pune trasatura bootsplash, iar IMAGE_CMD:ubi:append din vusolose.conf copiaza
#   ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin (BOOTLOGO_FILENAME) in vuplus/solose. Fisierul il face sigla distributiei (la
#   reteta ei de sigla, do_deploy: splash480.bmp pe vusolose, ca pe vusolo4k); hdsatelit-bootlogo nu il face, iar prima
#   constructie Solo SE a cazut acolo (06.11.2026, 13:42: cp ... splash_cfe_auto.bin: No such file). Al nostru:
#   files/hds-splash-vuplus.bmp, BMP 720 x 480 x 24 (1036854 o, ca splash480.bmp) facut din backdrop.mvi (sigla HD Satelit),
#   acelasi fisier ca la lotul vuplus4k (Solo 4K, Uno 4K SE, Duo 4K; HDS_SPLASH_VUPLUS de mai sus). Prepend: intra
#   inainte de randurile masinii.
IMAGE_CMD:ubi:prepend:vusolose = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
# Zgemma Star S (MSS): airdigital-mipsel.inc copiaza ${DEPLOY_DIR_IMAGE}/splash.bin (BOOTLOGO_FILENAME) in zgemma/sh1; e un
# BMP 720 x 576 x 24 (cel din imaginea publica OE-Alliance 6.0 a masinii), adica formatul siglei noastre GigaBlue
IMAGE_CMD:ubi:prepend:sh1 = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:ubi:prepend:vusolo2 = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:ubi:prepend:vuduo2 = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
IMAGE_CMD:ubi:prepend:vuzero = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
# - compresia UBIFS: mkfs.ubifs pune implicit lzo; zlib strange mai bine (planul de marime e socotit cu zlib), iar
#   nucleul Solo SE (linux-vuplus 3.13.5, defconfig_proxy) are CONFIG_UBIFS_FS_ZLIB=y. MKFS_EXTRA intra in MKUBIFS_ARGS
#   (vuplus.inc). Fara zstd: nucleul 3.13.5 nu il stie.
MKFS_EXTRA:hdsflashmic = "-x zlib"
# Pe NAND mic pastram sursele si compilatele, fara coloanele suplimentare din
# urmele Python. Instructiunile, docstringurile si numerele randurilor raman.
HDS_PYC_COMPACTE_TOOL := "${THISDIR}/files/hds-pyc-compacte.py"
do_image[file-checksums] += "${HDS_PYC_COMPACTE_TOOL}:True"
do_image[depends] += "${@'python3-native:do_populate_sysroot' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else ''}"
IMAGE_PREPROCESS_COMMAND:prepend:hdsflashmic = "hds_compacte_compilate; "
python hds_compacte_compilate () {
    import subprocess
    subprocess.check_call([d.getVar('STAGING_BINDIR_NATIVE') + '/python3-native/python3',
        '-X', 'no_debug_ranges', d.getVar('HDS_PYC_COMPACTE_TOOL'),
        d.getVar('IMAGE_ROOTFS'), d.getVar('PYTHON_BASEVERSION')])
}
# Vu+ Duo2 (V22): aceeasi compresie zlib (defconfig_proxy vuduo2: CONFIG_UBIFS_FS_ZLIB=y); pragul de 400 MiB e socotit cu ea
MKFS_EXTRA:vuduo2 = "-x zlib"
# Zgemma Star S (MSS): sh1.conf da MKUBIFS_ARGS intreg, fara ${MKFS_EXTRA}; nucleul linux-airdigital 4.10.12 (defconfig sh1)
# are CONFIG_UBIFS_FS_ZLIB=y, deci aceeasi compresie zlib ca pe Solo SE
MKUBIFS_ARGS:append:sh1 = " -x zlib"
# Hitube 4K / Combo (u55, HTB1912A): dinobot-ubi.inc gives MKUBIFS_ARGS without ${MKFS_EXTRA}; the u55 defconfig of
# linux-dinobot 4.4.35 has CONFIG_UBIFS_FS_ZLIB=y (and LZO), so zlib as on Solo SE and Star S, for the space above
MKUBIFS_ARGS:append:u55 = " -x zlib"
# - paza marimii: sistemul (root_cfe_auto.bin, UBI) peste HDS_FLASH_MIC_MAXIM_MIB opreste constructia. Pe Solo SE V1
#   UBIFS are ~211 MiB (1745 LEB), din care df arata ~194 MiB; 150 MiB lasa macar ~44 MiB pentru setari, canale, EPG si
#   pachetele instalate de om. Planul (lucru-sesiune/oe-60/mips-solose/STADIU.md) socoteste ~110-120 MB.
#   IMG0212A (02.12.2026): Actualizarea 5 are 154 MiB pe Solo SE fara semnalele de calibrare (0.8.0: 145,5): enigma2 +8,9
#   MiB necomprimat (codul rundelor A3-A5), Bluetooth USB (BT1) +4,8, tema, FFmpeg; scoaterea Wi-Fi USB si a Bluetooth-ului
#   din imagine ar castiga numai ~0,3 + ~1,9 MiB UBI (masurat), deci nu ajunge si ar lua functii. Limita urca la 158 MiB:
#   raman macar ~36 MiB in df pentru setari, canale, EPG si pachete (~31 cu semnalele r1 aduse de Actualizarea 3) si ~4 MiB
#   pentru actualizarea urmatoare.
HDS_FLASH_MIC_MAXIM_MIB ?= "158"
# Vu+ Duo2 (V22): NAND de 1 GB, imaginea are si completarile (~+80 MiB fata de Solo SE, ~230 MiB asteptat); 400 MiB lasa
# sute de MiB pentru setari, canale, EPG si pachete (de ajustat cand testerul trimite /proc/mtd)
HDS_FLASH_MIC_MAXIM_MIB:vuduo2 = "400"
# Formuler F1 (MDC1912B): NAND of 512 MB, rootfs mtd2 = all after 0xb00000 (formuler_partition_layout.patch), ~501 MiB; 350 MiB
# leaves ~150 MiB for settings, channels, EPG and packages (to be adjusted when a tester sends /proc/mtd)
# VAL2712A (28.12.2026): 350 was an estimate from before the rule of 21.12 for the 400-505 MiB models (hds-nand-budget.py): the system
# stays whole while 20% and 80 MiB of the partition are free. 0.8.2 has 364 MiB of 501, 137 free (27%), and the build had chosen the
# whole form; the old number stopped it. 400 = 80% of 501, the exact check keeps 4 MiB below it.
HDS_FLASH_MIC_MAXIM_MIB:formuler1 = "400"
# Hitube 4K / Combo (u55, HTB1912A): NAND with the UBI volume of the system at 427.7 MiB in df on the receivers in Algeria
# (AS661), where an HD Satelit 0.8.0 built from our source used 333 MiB (78%); 0.8.1 is ~20% bigger than 0.8.0 (V20:
# 509.6 -> 611.0 MiB of files). 380 MiB of rootfs.bin leaves ~45-50 MiB for settings, channels, EPG and packages; a build
# above it stops here (what to leave out then is for Eduard to decide, not cut here).
HDS_FLASH_MIC_MAXIM_MIB:u55 = "380"
HDS_NAND_TOLERANTA ?= "0"
hds_paza_marime_flash_mic() {
	zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
	octeti=$(unzip -l "$zip_imagine" "${IMAGEDIR}/${ROOTFS_FILE}" | awk -v f="${IMAGEDIR}/${ROOTFS_FILE}" '$4 == f { print $1 }')
	[ -n "$octeti" ] || bbfatal "paza marimii: nu gasesc ${IMAGEDIR}/${ROOTFS_FILE} in $zip_imagine"
	mib=$(expr "$octeti" / 1048576)
	[ "$mib" -le "${HDS_FLASH_MIC_MAXIM_MIB}" ] || \
		bbfatal "paza marimii: sistemul are $mib MiB (${ROOTFS_FILE}), peste ${HDS_FLASH_MIC_MAXIM_MIB} MiB: nu ar mai ramane loc pentru setari si canale"
	python3 ${HDS_NAND_BUDGET} "$octeti" "${HDS_NAND_CAPACITY}" "${HDS_FLASH_MIC_MAXIM_MIB}" "${HDS_NAND_FORMA}" "${HDS_NAND_TOLERANTA}" || bbfatal "NAND capacity exceeded"
	if grep -q ^ATENTIE ${HDS_NAND_FORMA} 2>/dev/null; then bbwarn "NAND ${MACHINE}: $(tail -n 1 ${HDS_NAND_FORMA})"; fi
	bbnote "paza marimii: ${ROOTFS_FILE} are $octeti octeti ($mib MiB, limita ${HDS_FLASH_MIC_MAXIM_MIB} MiB)"
}
# - copia sistemului ca arhiva, pentru masuratori si verificari (marimi_pachete_rootfs.py, verifica-rootfs-060.py,
#   compara-manifest): pe NAND imaginea e UBI, care nu se citeste pe PC. Se face inainte de tipurile de imagine (care
#   ruleaza in paralel si dintre care ubifs goleste /tmp si /boot din radacina), nu intra in zip si nu se publica.
IMAGE_PREPROCESS_COMMAND:append:hdsflashmic = " hds_copie_sistem_flash_mic"
# Vu+ Duo2 (V22): NAND fara hdsflashmic, dar verificatorii NAND citesc tot copia sistemului
IMAGE_PREPROCESS_COMMAND:append:vuduo2 = " hds_copie_sistem_flash_mic"
IMAGE_PREPROCESS_COMMAND:append:formuler1 = " hds_copie_sistem_flash_mic"
# Hitube 4K / Combo (u55, HTB1912A): NAND without hdsflashmic; the NAND checker reads the copy of the system too
IMAGE_PREPROCESS_COMMAND:append:u55 = " hds_copie_sistem_flash_mic"
hds_copie_sistem_flash_mic() {
	tar -cjf ${IMGDEPLOYDIR}/${IMAGE_NAME}.sistem.tar.bz2 -C ${IMAGE_ROOTFS} . || bbfatal "copia sistemului nu s-a facut"
}

# H7: acelasi defconfig ca H17, verificat din nou pentru portul V13.
BAD_RECOMMENDATIONS:remove:h7 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# H7: ext4-ul radacinii e cat partitia lui (ZHS0512A, 05.12.2026). Clasa masinii, airdigital-emmc_image_multiboot.bbclass
# (meta-airdigital), face p3 linuxrootfs de ROOTFS_PARTITION_SIZE = 1048576 KiB (1 GiB), cu STARTUP root=/dev/mmcblk0p3
# rootsubdir=linuxrootfs1; locurile 2-4 stau pe userdata (p8). La fel geamanul AX HD51 (hdemmc_image_multiboot): disk.img-ul
# nostru 0.8.0 din 27.11 are p3 de 1048576 KiB si ext4-ul de 786432 KiB. Cei 655360 KiB de aici veneau de la H17, unde
# limita e userdata-ul din disk.img-ul de 1 GiB al clasei 16gb, nu partitia H7; A5 (568,8 MiB) nu mai incapea in ei cu 5%
# rezerva. resizerootfs nu intra (hds-zgemma-h7.inc), deci ext4-ul din disk.img nu creste pe receptor: trebuie sa fie cat
# partitia. _multi.zip are rootfs.tar.bz2, dezarhivat in p3/linuxrootfs1. Proba: R/ZHS0512A, test_zhs0512a_h7_loc_080.
IMAGE_ROOTFS_SIZE:h7 = "1048576"
IMAGEDIR:zgemmah7 = "zgemma/h7"
HDS_MARCAJ_ZIP:zgemmah7 = "${IMAGE_NAME}_multi.zip"

# Poarta de marime a radacinii (IMG0212A, 02.12.2026): Actualizarea 5 a trecut de do_rootfs pe SF8008 si a cazut abia la
# do_image_octagonemmc (mkfs.ext4: Could not allocate block), fiindca ext4-ul de recuperare are marime fixa
# (IMAGE_ROOTFS_SIZE, 768 MiB cu -i 4096 = 702,2 MiB loc de date). Ultimul pas din ROOTFS_POSTPROCESS_COMMAND (sfarsitul lui
# do_rootfs, inainte de do_image si de orice do_image_*), cu HDS_POARTA_ADAOS_MIB pentru ce pune do_image dupa el
# (licentele din hds_licente_imagine: ~500 de fisiere, 2,8 MiB in blocuri pe SF8008; ld.so.cache). In do_image poarta nu
# a stat in do_image o singura constructie (a4ab53313), cand bitbake a scris o data "Taskhash mismatch" la do_image (cauza
# nedovedita: basehash-ul se potrivea); in do_rootfs nu s-a vazut niciodata, deci ramane aici;
# files/hds-poarta-marime.py socoteste ocuparea radacinii in blocuri de 4 KiB si o compara cu:
# - locul de date al ext4-ului fix, pentru fiecare tip de imagine din IMAGE_FSTYPES care face mkfs.ext4 pe IMAGE_ROOTFS_SIZE
#   (clasele HiSilicon ale producatorilor), cu HDS_REZERVA_RADACINA_PROCENT rezerva pentru actualizarile urmatoare;
# - pe NAND (ubi): UBIFS estimat cu zlib pe bucati de 4 KiB x HDS_FACTOR_UBI (masurat pe Solo SE 0.8.0: 145,5 / 134,7)
#   fata de limita care exista deja dupa imagine (HDS_NAND_UBI_MAX pe ZGEMMA H8, altfel HDS_FLASH_MIC_MAXIM_MIB); limitele
#   acelea au deja rezerva pentru setari, canale si pachete (150 din ~194 MiB pe Solo SE), deci fara alte 5%; fiindca e o
#   estimare (~2-3%), aici opreste numai o depasire de peste 3%, iar paza exacta a fisierului UBI ramane dupa imagine.
# Masinile fara memorie de marime fixa (tar.bz2 / zip pe partitii mari) primesc numai o nota. Cand trece, randul BUN cu
# marimile ramane in log.do_rootfs (si in ${T}/poarta-marime.txt); cand nu, bbfatal cu marimile si cele mai mari pachete.
HDS_POARTA_MARIME_TOOL := "${THISDIR}/../../files/hds-poarta-marime.py"
HDS_POARTA_MARIME ?= "1"
HDS_REZERVA_RADACINA_PROCENT ?= "5"
HDS_FACTOR_UBI ?= "1.08"
# factorul masurat pe 0.8.0 (fisierul UBI / UBIFS estimat): Solo SE 1,080, Duo2 1,074, ZGEMMA H8.2H Plus 1,050, H8.2H SE 1,046
HDS_FACTOR_UBI:vuduo2 = "1.075"
HDS_FACTOR_UBI:h8 = "1.05"
HDS_FACTOR_UBI:h8se = "1.05"
HDS_POARTA_ADAOS_MIB ?= "4"
do_rootfs[file-checksums] += "${HDS_POARTA_MARIME_TOOL}:True"
# cu spatiu la coada: image.bbclass lipeste dupa noi IMAGE_TYPEDEP:<tip> fara spatiu (altfel iese un nume de variabila lipit)
do_rootfs[vardeps] += "HDS_POARTA_MARIME HDS_REZERVA_RADACINA_PROCENT HDS_FACTOR_UBI HDS_POARTA_ADAOS_MIB IMAGE_ROOTFS_SIZE HDS_FLASH_MIC_MAXIM_MIB "
python hds_poarta_marime_radacina () {
    import importlib.util
    if d.getVar('HDS_POARTA_MARIME') != '1':
        bb.warn('poarta de marime: oprita (HDS_POARTA_MARIME=%s)' % d.getVar('HDS_POARTA_MARIME'))
        return
    spec = importlib.util.spec_from_file_location('hds_poarta_marime', d.getVar('HDS_POARTA_MARIME_TOOL'))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    ubi = 'ubi' in (d.getVar('IMAGE_FSTYPES') or '').split()
    maxim = 0
    if ubi:
        octeti = (d.getVar('HDS_NAND_UBI_MAX') or '').strip()
        maxim = int(octeti) // 1048576 if octeti.isdigit() else int(d.getVar('HDS_FLASH_MIC_MAXIM_MIB') or '0')
    root = d.getVar('IMAGE_ROOTFS')
    if ubi and d.getVar('HDS_VUSOLO_NAND') == '1':
        # Estimate the very same layout handed to mkfs.ubifs, including the loop image.
        bb.build.exec_func('hds_solo_stage', d)
        root = d.getVar('WORKDIR') + '/solo-stage/root'
    bun, randuri = modul.verifica(root, d.getVar, int(d.getVar('HDS_REZERVA_RADACINA_PROCENT')),
                                  float(d.getVar('HDS_FACTOR_UBI')), maxim, ubi,
                                  int(d.getVar('HDS_POARTA_ADAOS_MIB') or '0') * 256)
    raport = os.path.join(d.getVar('T'), 'poarta-marime.txt')
    with open(raport, 'w') as f:
        f.write('\n'.join(randuri) + '\n')
    if not bun:
        bb.fatal('poarta de marime (%s): radacina nu incape in memoria modelului cu rezerva; %s' % (
            d.getVar('MACHINEBUILD'), ' | '.join(randuri)))
    for r in randuri:
        bb.note('poarta de marime: ' + r)
}
# INS1112A: cache factory pentru parserul propriu, numai H8. Pereche cu imaginea
# d2f5779d6 (cache1900cd48e); hashul refuza folosirea accidentala cu sursa veche. FIN1312A 13.12: hashul lui
# HdsComponenteTema.py din 0.8.1 cf5e40f32 (BTR1212R c2feb99e9 schimba numai citirea cacheului, nu forma lui).
HDS_REFERINTE_FACTORY_TOOL := "${THISDIR}/../../files/hds-referinte-precalculeaza.py"
# UNR1712G 18.12.2026: lot G translated only comments and docstrings of HdsComponenteTema.py (code checked identical to
# cf5e40f32, _SCHEMA_REFERINTE 1), so the cache form is unchanged; hash of the file at 0.8.1 7040ee1f5f.
# CAN2112A 21.12.2026: 0.8.2 adds only lipsaDinExtensie (FAV1612R 691362cf5) to the file; the parsers, the cache writer and
# _SCHEMA_REFERINTE 1 are byte for byte the same, so the cache form is unchanged. Only h8 runs this step.
# UNI2212A 22.12.2026: EXD2212A a29a890d8 changes only salveaza (the copy made before a removal) in the file; the parsers, the cache writer and
# _SCHEMA_REFERINTE 1 are the same.
HDS_REFERINTE_FACTORY_SHA256 = "4a76a228e597ac8f9dab5a7d3eaa4474cd672eaf62761a7c082c941b6ea45152"
do_rootfs[depends] += "${@'python3-native:do_populate_sysroot' if d.getVar('MACHINE') == 'h8' else ''}"
do_rootfs[file-checksums] += "${HDS_REFERINTE_FACTORY_TOOL}:True"
do_rootfs[vardeps] += "HDS_REFERINTE_FACTORY_SHA256 SOURCE_DATE_EPOCH "
python hds_precalculeaza_referinte_tema() {
    import subprocess
    if d.getVar('MACHINE') != 'h8':
        return
    epoch = d.getVar('SOURCE_DATE_EPOCH') or ''
    if not epoch.isascii() or not epoch.isdecimal() or len(epoch) > 10 or int(epoch) > 9223372036:
        bb.fatal('Cache factory: SOURCE_DATE_EPOCH invalid')
    program = d.getVar('STAGING_BINDIR_NATIVE') + '/python3-native/python3'
    args = [program, d.getVar('HDS_REFERINTE_FACTORY_TOOL'), d.getVar('IMAGE_ROOTFS'),
            '--source-sha256', d.getVar('HDS_REFERINTE_FACTORY_SHA256'),
            '--source-date-epoch', epoch, '--root-owner']
    rezultat = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if rezultat.returncode:
        bb.fatal('Cache factory referinte refuzat: ' + rezultat.stdout)
    bb.note('Cache factory referinte verificat: ' + rezultat.stdout.strip())
}
# Cache-ul intra in calculul de marime, dupa instalarile/curatenia rootfs.
ROOTFS_POSTPROCESS_COMMAND:append = " hds_precalculeaza_referinte_tema"
require recipes-local/images/hds-nand-budget.inc
ROOTFS_POSTPROCESS_COMMAND:append = " hds_nand_ubi_base"
ROOTFS_POSTPROCESS_COMMAND:append = " hds_poarta_marime_radacina"

# Qviart DUAL 4K UHD (V11, 13.11.2026; masina dagsmv200, MACHINEBUILD dual, meta-dags): HiSilicon Hi3798MV200 cu asezarea
# Android a memoriei interne (31 de partitii; nucleul locului 1 pe mmcblk0p26 = linuxkernel1, sistemul pe mmcblk0p30 = rootfs,
# subdosarul linuxrootfs1; bootargs.bin din dags-partitions-dual 20230911 si STARTUP_1 din dags-bootoptions-dual). MTD_KERNEL
# vine pe p26 din conf/distro/hdsatelit.conf (OE-Alliance spune p27, locul 2). Acelasi corp ca ustym4kpro: masina are o
# singura constructie (MACHINEBUILDS: dual), deci suprascrierea e pe MACHINE (meta-dags nu pune MACHINEBUILD in OVERRIDES).
hds_reguli_model:dagsmv200() {
	[ "${MACHINEBUILD}" = "${HDS_MODEL_MACHINEBUILD}" ] || bbfatal "paza de model: regulile sunt pentru ${HDS_MODEL_MACHINEBUILD}, constructia e pentru ${MACHINEBUILD}"
	[ "${MTD_KERNEL}" = "${HDS_MODEL_KERNEL_PART}" ] || bbfatal "paza de model: nucleul masinii e pe ${MTD_KERNEL}, regulile spun ${HDS_MODEL_KERNEL_PART}"
	[ "${MTD_ROOTFS}" = "${HDS_MODEL_ROOTFS_PART}" ] || bbfatal "paza de model: sistemul masinii e pe ${MTD_ROOTFS}, regulile spun ${HDS_MODEL_ROOTFS_PART}"
	[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="
	hds_dosar="${HDS_MODEL_UPD_PATH}"
	if [ -n "$hds_dosar" ]; then
		case "$hds_dosar" in
			/*[!A-Za-z0-9_./-]*|[!/]*) bbfatal "paza de model: dosarul de recuperare $hds_dosar nu e o cale sigura" ;;
		esac
		[ ${#hds_dosar} -le 60 ] || bbfatal "paza de model: dosarul de recuperare are peste 60 de caractere"
	fi
	case "${HDS_MODEL_CONFIRMAT}" in
		''|nu) ;;
		*) bbfatal "paza de model: confirmat=${HDS_MODEL_CONFIRMAT} (poate fi numai nu)" ;;
	esac
	printf '%s\n' \
		"# HD Satelit: receptorul pentru care e construita imaginea (paza de model)" \
		"format=1" \
		"distro=${DISTRO_NAME}" \
		"version=${DISTRO_VERSION}" \
		"model=${HDS_MODEL_NUME}" \
		"machine=${MACHINE}" \
		"machinebuild=${MACHINEBUILD}" \
		"chip=${HDS_MODEL_CIP}" \
		"boxtype=${HDS_MODEL_BOXTYPE}" \
		"hw=${HDS_MODEL_HW}" \
		"partitions=${HDS_MODEL_PARTITII}" \
		"kernel_name=${HDS_MODEL_KERNEL_NAME}" \
		"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \
		"kernel_part=${HDS_MODEL_KERNEL_PART}" \
		"kernel_kib=${HDS_MODEL_KERNEL_KIB}" \
		"rootfs_part=${HDS_MODEL_ROOTFS_PART}"
	[ -z "$hds_dosar" ] || printf 'upd_path=%s\n' "$hds_dosar"
	[ -z "${HDS_MODEL_EMMC_MIN}" ] || printf 'emmc_min_kib=%s\n' "${HDS_MODEL_EMMC_MIN}"
	[ -z "${HDS_MODEL_EMMC_MAX}" ] || printf 'emmc_max_kib=%s\n' "${HDS_MODEL_EMMC_MAX}"
	[ -z "${HDS_MODEL_STOCARE}" ] || printf 'stocare=%s\n' "${HDS_MODEL_STOCARE}"
	[ -z "${HDS_MODEL_CONFIRMAT}" ] || printf 'confirmat=%s\n' "${HDS_MODEL_CONFIRMAT}"
	[ -z "${HDS_MODEL_FAMILIE}" ] || printf 'familie=%s\n' "${HDS_MODEL_FAMILIE}"
	[ -z "${HDS_MODEL_ID}" ] || printf 'model_id=%s\n' "${HDS_MODEL_ID}"
	[ -z "${HDS_MODEL_ALTA_PLACA}" ] || printf 'alta_placa=%s\n' "${HDS_MODEL_ALTA_PLACA}"
}

# Qviart DUAL 4K UHD (V11, 13.11.2026; masina dagsmv200, MACHINEBUILD dual): tipul de imagine al masinii e dagsemmc
# (meta-dags, dags-emmc_image.bbclass si IMAGE_CMD:dagsemmc:append din dags-hisi.inc). Acolo ${IMAGE_NAME}_mmc.zip se face cu
# „zip -j”, deci FARA dosar: imageversion, kernel.bin si rootfs.tar.bz2 stau la radacina arhivei (ca in imaginea publica
# OE-Alliance pentru dual, 13.11.2026). Actualizarea din meniu (Screens/HdsSoftwareUpdate.py) cauta kernel.bin si
# rootfs.tar.bz2 oriunde in arhiva si marcajul langa ele, deci marcajul intra tot la radacina: acelasi corp ca
# hds_marcaj_model_zip, fara ${IMAGEDIR}/ in cai, numai pe dagsmv200. ${IMAGE_NAME}_restore_mmc.zip (dual/apploader.bin,
# kernel.bin, rootfs.ext4, imageversion: recuperarea producatorului de pe stick) nu se atinge.
hds_marcaj_model_zip:dagsmv200() {
	zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
	dosar="${WORKDIR}/hds-marcaj-model"
	gol=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
	[ -f "$zip_imagine" ] || bbfatal "paza de model: lipseste $zip_imagine"
	for f in ${KERNEL_FILE} ${ROOTFS_FILE} imageversion; do
		unzip -l "$zip_imagine" "$f" > /dev/null || bbfatal "paza de model: lipseste $f la radacina zip-ului"
	done
	kernel_sha=$(unzip -p "$zip_imagine" "${KERNEL_FILE}" | sha256sum | cut -d' ' -f1)
	rootfs_sha=$(unzip -p "$zip_imagine" "${ROOTFS_FILE}" | sha256sum | cut -d' ' -f1)
	versiune=$(unzip -p "$zip_imagine" "imageversion" | head -n 1 | tr -cd 'A-Za-z0-9_.+-')
	[ -n "$kernel_sha" ] && [ "$kernel_sha" != "$gol" ] || bbfatal "paza de model: ${KERNEL_FILE} din zip e gol"
	[ -n "$rootfs_sha" ] && [ "$rootfs_sha" != "$gol" ] || bbfatal "paza de model: ${ROOTFS_FILE} din zip e gol"
	[ -n "$versiune" ] || bbfatal "paza de model: imageversion din zip e gol"
	rm -rf "$dosar"
	mkdir -p "$dosar"
	hds_reguli_model > "$dosar/hdsatelit-model"
	printf '%s\n' "imageversion=$versiune" "kernel_sha256=$kernel_sha" "rootfs_sha256=$rootfs_sha" \
		>> "$dosar/hdsatelit-model"
	(cd "$dosar" && zip -q -X "$zip_imagine" "hdsatelit-model") || bbfatal "paza de model: marcajul nu a intrat in zip"
	unzip -p "$zip_imagine" "hdsatelit-model" | cmp -s - "$dosar/hdsatelit-model" || \
		bbfatal "paza de model: marcajul din zip difera de cel scris"
	bbnote "paza de model: hdsatelit-model la radacina $zip_imagine (kernel $kernel_sha, rootfs $rootfs_sha)"
}
IMAGE_CMD:dagsemmc:append = " hds_marcaj_model_zip; "

# QVA0112A: arhiva obisnuita, fara recuperare sau modificarea incarcatorului.
IMAGEDIR:dagsmv200 = "dual"
IMAGE_ROOTFS_SIZE:dagsmv200 = "786432"
IMAGE_FSTYPES:dagsmv200 = "tar.bz2"
IMAGE_FSTYPES:pulse4k = "tar.bz2"
IMAGE_FSTYPES:pulse4kmini = "tar.bz2"
# Generatoarele BSP amesteca arhiva obisnuita cu recuperarea. Aici se face
# exclusiv zip-ul de slot; nu se construieste imaginea de disc.
IMAGE_POSTPROCESS_COMMAND:append:dagsmv200 = " hds_qva_zip; "
IMAGE_POSTPROCESS_COMMAND:append:pulse4k = " hds_qva_zip; "
IMAGE_POSTPROCESS_COMMAND:append:pulse4kmini = " hds_qva_zip; "
hds_qva_zip() {
    zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
    rm -f "$zip_imagine"
    [ -s "${DEPLOY_DIR_IMAGE}/uImage" ] || bbfatal "QVA: nucleul lipseste sau este gol"
    [ -s "${IMGDEPLOYDIR}/${IMAGE_NAME}.tar.bz2" ] || bbfatal "QVA: sistemul lipseste sau este gol"
    dosar="${WORKDIR}/hds-qva-zip"
    rm -rf "$dosar"
    install -d "$dosar"
    cale="$dosar/${IMAGEDIR}"
    [ "${MACHINE}" != dagsmv200 ] || cale="$dosar"
    install -d "$cale"
    install -m 0644 "${DEPLOY_DIR_IMAGE}/uImage" "$cale/${KERNEL_FILE}"
    install -m 0644 "${IMGDEPLOYDIR}/${IMAGE_NAME}.tar.bz2" "$cale/${ROOTFS_FILE}"
    printf '%s\n' "${IMAGE_NAME}" > "$cale/imageversion"
    if [ "${MACHINE}" != dagsmv200 ]; then
        printf '%s\n' "${IMAGE_NAME}_mmc.zip" > "$dosar/unforce_${MACHINE}.txt"
    fi
    hds_reguli_model > "$cale/hdsatelit-model"
    kernel_sha=$(sha256sum "$cale/${KERNEL_FILE}" | cut -d' ' -f1)
    rootfs_sha=$(sha256sum "$cale/${ROOTFS_FILE}" | cut -d' ' -f1)
    printf '%s\n' "imageversion=${IMAGE_NAME}" "kernel_sha256=$kernel_sha" "rootfs_sha256=$rootfs_sha" >> "$cale/hdsatelit-model"
    zip_imagine="${DEPLOY_DIR_IMAGE}/${HDS_MARCAJ_ZIP}"
    [ ! -e "$zip_imagine" ] || rm -f "$zip_imagine"
    (cd "$dosar" && zip -q -X -r "$zip_imagine" .) || bbfatal "QVA: arhiva nu a fost creata"
}

do_image_complete[depends] += "${@'virtual/kernel:do_deploy zip-native:do_populate_sysroot' if d.getVar('MACHINE') in ('dagsmv200', 'pulse4k', 'pulse4kmini') else ''}"

# GigaBlue UHD QUAD 4K si UE 4K: platforma Broadcom legacy.
BAD_RECOMMENDATIONS:remove:gbquad4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
BAD_RECOMMENDATIONS:remove:gbue4k = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
IMAGEDIR:gbquad4k = "gigablue/quad4k"
IMAGEDIR:gbue4k = "gigablue/ue4k"
HDS_MARCAJ_ZIP:gbquad4k = "${IMAGE_NAME}_usb.zip"
HDS_MARCAJ_ZIP:gbue4k = "${IMAGE_NAME}_usb.zip"
IMAGE_CMD:tar:prepend:gbquad4k = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:tar:prepend:gbue4k = "install -m 0644 ${HDS_SPLASH_GIGABLUE} ${DEPLOY_DIR_IMAGE}/splash.bin; "
IMAGE_CMD:tar:append:gbquad4k = "; hds_marcaj_model_zip; "
IMAGE_CMD:tar:append:gbue4k = "; hds_marcaj_model_zip; "

# Pachete pentru feed; nu intra in radacina imaginii. Alegerea vorbirii locale le cere.
EXTRA_IMAGEDEPENDS:append = " ${@'hds-vorbire hds-piper' if d.getVar('TARGET_ARCH') == 'aarch64' or 'neon' in (d.getVar('TUNE_FEATURES') or '').split() else ''}"
# PRP2112A: vocea romaneasca Paul, fara internet (RHVoice), pe orice procesor; modelele de vorbire nu mai sunt pachete
# (Components/HdsVorbireModele.py le aduce pe stick)
EXTRA_IMAGEDEPENDS:append = " hds-paul"
# Vu+ Solo: incarcatorul cere extensia jffs2, dar continutul este UBI.
# Nu exista initrd separat in arhiva acestei masini.
IMAGEDIR:vusolo = "vuplus/${UPDATE_DIR}"
HDS_MARCAJ_ZIP:vusolo = "${IMAGE_NAME}_usb.zip"
IMAGE_CMD:ubi:prepend:vusolo = "install -m 0644 ${HDS_SPLASH_VUPLUS} ${DEPLOY_DIR_IMAGE}/splash_cfe_auto.bin; "
# 128 MB NAND: plafon conservator, de masurat la prima constructie.
# Daca baza il depaseste, constructia se opreste; limita nu se relaxeaza.
HDS_FLASH_MIC_MAXIM_MIB:vusolo = "80"
# The coordinator, 26.12.2026, 17:12: the 2% that the rule has at the large models, here too: 0.8.2 takes 51.3% (59.5 of 116 MiB), 56.5 MiB stay free, and nothing
# is moved or left out.
HDS_NAND_TOLERANTA:vusolo = "2"
# Match the measured zlib image without changing the BSP erase geometry.
MKUBIFS_ARGS:remove:vusolo:hdsflashmic = "-x favor_lzo -X 1"
MKFS_EXTRA:vusolo:hdsflashmic = "-F -xzlib"
require hdsatelit-image-fbr.inc
