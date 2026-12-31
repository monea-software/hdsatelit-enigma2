SUMMARY = "Drivere Bluetooth si HID pentru adaptoarele USB"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PACKAGE_ARCH = "${MACHINE_ARCH}"
# 12.12 coord: INHIBIT_DEFAULT_DEPS e citit NEEXPANDAT de base.bbclass, deci ${@...} il facea mereu adevarat si
# dm900/dm920 ramaneau fara compilator (arm-oe-linux-gnueabi-gcc: command not found). Se pune numai in python () mai jos.
do_configure[noexec] = "1"
# BTU1212A: BitBake socoteste noexec orice valoare setata (si ''), deci dm900/dm920 ramaneau fara do_compile
# si hds-uhid-shim.so nu se construia. Flagul se pune numai unde nu exista shim-ul.
python () {
    if d.getVar('MACHINE') not in ('dm900', 'dm920'):
        d.setVarFlag('do_compile', 'noexec', '1')
        d.setVar('INHIBIT_DEFAULT_DEPS', '1')
}
S = "${UNPACKDIR}"
ALLOW_EMPTY:${PN} = "1"
# NEU1212A: r8 = r6 (bts1212h), r5.asr1 (asr1212m) si r6 (tur1212h), cu sufixele din varf.
PR = "r8"
PR:append = ".dab1212a1"
SRC_URI = "file://99-hds-bluetooth-taste.rules file://98-hds-btusb-realtek.rules file://hds-btusb-realtek"
HDS_BT_LEGACY = "${@'1' if d.getVar('MACHINE') in ('dm900', 'dm920') else '0'}"
# This revision segment must sort after the existing .tur1212g1 segment.
PR:append = "${@'.update1612v1' if d.getVar('HDS_BT_LEGACY') == '1' else ''}"
PR:append = "${@'.update16124p1' if d.getVar('HDS_BT_LEGACY') == '1' else ''}"
SRC_URI:append:dm900 = " file://hds-btreconnect.sh file://hds-bt-keyremap.py file://hds-btreconnect.init file://hds-uhid-shim.c"
SRC_URI:append:dm920 = " file://hds-btreconnect.sh file://hds-bt-keyremap.py file://hds-btreconnect.init file://hds-uhid-shim.c"

inherit update-rc.d
INITSCRIPT_NAME = "hds-btreconnect"
INITSCRIPT_PACKAGES = "${@d.getVar('PN') if d.getVar('HDS_BT_LEGACY') == '1' else ''}"
INITSCRIPT_PARAMS = "start 25 2 3 4 5 . stop 15 0 1 6 ."

do_compile() {
    if [ "${HDS_BT_LEGACY}" = "1" ]; then
        ${CC} ${CPPFLAGS} ${CFLAGS} -fPIC -shared ${LDFLAGS} -o ${B}/hds-uhid-shim.so ${UNPACKDIR}/hds-uhid-shim.c
    fi
}

do_install() {
    install -d ${D}${sysconfdir}/udev/rules.d
    install -m 0644 ${UNPACKDIR}/99-hds-bluetooth-taste.rules ${D}${sysconfdir}/udev/rules.d/
    install -m 0644 ${UNPACKDIR}/98-hds-btusb-realtek.rules ${D}${sysconfdir}/udev/rules.d/
    install -d ${D}${libdir}/udev
    install -m 0755 ${UNPACKDIR}/hds-btusb-realtek ${D}${libdir}/udev/
    if [ "${HDS_BT_LEGACY}" = "1" ]; then
        install -d ${D}${libdir}/hdsatelit ${D}${sysconfdir}/init.d
        install -d ${D}${sysconfdir}/modules-load.d
        printf 'uhid\nuinput\n' > ${D}${sysconfdir}/modules-load.d/hds-uhid.conf
        install -m 0755 ${UNPACKDIR}/hds-btreconnect.sh ${D}${libdir}/hdsatelit/
        install -m 0755 ${UNPACKDIR}/hds-bt-keyremap.py ${D}${libdir}/hdsatelit/
        install -m 0755 ${UNPACKDIR}/hds-btreconnect.init ${D}${sysconfdir}/init.d/hds-btreconnect
        install -m 0755 ${B}/hds-uhid-shim.so ${D}${libdir}/hdsatelit/
    fi
}
FILES:${PN} += "${sysconfdir}/udev/rules.d/99-hds-bluetooth-taste.rules"
FILES:${PN} += "${sysconfdir}/udev/rules.d/98-hds-btusb-realtek.rules ${libdir}/udev/hds-btusb-realtek"
FILES:${PN}:append:dm900 = " ${libdir}/hdsatelit ${sysconfdir}/init.d/hds-btreconnect ${sysconfdir}/modules-load.d/hds-uhid.conf"
FILES:${PN}:append:dm920 = " ${libdir}/hdsatelit ${sysconfdir}/init.d/hds-btreconnect ${sysconfdir}/modules-load.d/hds-uhid.conf"

# Configurarea este citita de init-ul BlueZ existent. Nu repornim serviciul la
# instalare si nu inlocuim fisierul de configurare care apartine pachetului BlueZ.
pkg_postinst:${PN}() {
    if [ "${HDS_BT_LEGACY}" = "1" ]; then
        # pe receptor nu exista comanda install (busybox fara appletul install): mkdir -p, ca la hds-navigator
        mkdir -p "$D${sysconfdir}/default"
        cfg="$D${sysconfdir}/default/bluetooth"
        if ! grep -q '^# HDS UHID inceput$' "$cfg" 2>/dev/null; then
            cat >> "$cfg" <<'HDS_UHID'
# HDS UHID inceput
case ":$LD_PRELOAD:" in
    *:/usr/lib/hdsatelit/hds-uhid-shim.so:*) ;;
    *) export LD_PRELOAD="/usr/lib/hdsatelit/hds-uhid-shim.so:$LD_PRELOAD" ;;
esac
# HDS UHID sfarsit
HDS_UHID
        fi
    fi
}

pkg_postrm:${PN}() {
    if [ "$1" = "remove" ] && [ "${HDS_BT_LEGACY}" = "1" ] && [ -f "$D${sysconfdir}/default/bluetooth" ]; then
        sed -i '/^# HDS UHID inceput$/,/^# HDS UHID sfarsit$/d' "$D${sysconfdir}/default/bluetooth" || :
    fi
}
# BlueZ is required. Kernel drivers may already be built in, and UHID is
# unavailable on some vendor kernels that still support classic HIDP.
RDEPENDS:${PN} = "bluez5"
RDEPENDS:${PN}:append:dm900 = " python3-core python3-fcntl python3-threading"
RDEPENDS:${PN}:append:dm920 = " python3-core python3-fcntl python3-threading"
# Install both HID paths wherever their module packages exist. Missing UHID
# must not make the classic feature (or BlueZ itself) uninstallable.
RRECOMMENDS:${PN} = "kernel-module-btusb kernel-module-hidp kernel-module-uhid kernel-module-hid-generic kernel-module-btbcm kernel-module-btintel kernel-module-btrtl kernel-module-btmtk"
PR:append = ".tur1212g1"
# BTF1512A (15.12.2026): firmware-ul stickurilor Realtek (RTL8761BU si celelalte, cu incarcatorul pentru nucleele vechi) si
# driverele controlerelor de jocuri, unde nucleul masinii le face ca module (pe HiSilicon hid-sony si xpad sunt incorporate,
# pe dm900/dm920 si Vu+ Uno 4K SE/Zero 4K sunt module; hid-playstation exista numai de la 5.12). Un pachet pe care nucleul
# nu-l face e trecut cu vederea (Recommends). Regula 98 leaga acum orice interfata Bluetooth ramasa fara driver.
PR:append = ".btf1512a1"
RRECOMMENDS:${PN}:append = " hdsatelit-firmware-bluetooth kernel-module-hid-sony kernel-module-hid-playstation kernel-module-xpad kernel-module-hid-microsoft"
# BTF1512A (Eduard 19:16): receptoarele IR pe USB (MCE/eHome, iMON) si decodoarele NEC/RC-5/RC-6, unde nucleul le face module
# (Dreambox: mceusb/imon/decodoarele =m; pe celelalte rc-core si decodoarele sunt incorporate, iar mceusb/imon lipsesc: vezi
# ramura btf1512a-strat-nucleu, pentru 0.8.2). Imaginea (Components/HdsControlere.py) porneste singura NEC, RC-5 si RC-6.
RRECOMMENDS:${PN}:append = " kernel-module-rc-core kernel-module-mceusb kernel-module-imon kernel-module-ir-nec-decoder kernel-module-ir-rc5-decoder kernel-module-ir-rc6-decoder kernel-module-rc-rc6-mce"
RRECOMMENDS:${PN}:append:dm900 = " kernel-module-uinput"
RRECOMMENDS:${PN}:append:dm920 = " kernel-module-uinput"
# BTV2012A (20.12.2026): Vu+ 4K receivers with the internal Bluetooth and the Vu+ BLE remote (VUPLUS-BLE-RCU).
# The repair proven on a Duo 4K SE 0.8.0 (AS290/AS292, 29.11.2026) loaded btusb, btbcm, btintel, hidp and uhid at boot.
# Without uhid BlueZ cannot create the HID-over-GATT input device, so the remote pairs but no key reaches enigma2
# (the same was found on dm900/dm920, see hds-uhid.conf above). The key map and the udev rule are not duplicated here:
# they stay in Components/HdsBluetoothTaste.py (image) and 99-hds-bluetooth-taste.rules (this package).
HDS_VUPLUS_BLE_MACHINES = "vuduo4kse vuuno4kse vuduo4k vuuno4k vuultimo4k vusolo4k vuzero4k vuduo4klite"
HDS_VUPLUS_BLE = "${@'1' if d.getVar('MACHINE') in d.getVar('HDS_VUPLUS_BLE_MACHINES').split() else '0'}"
# Only the Vu+ 4K packages change version; every other machine keeps its current package.
PR:append = "${@'.btv2012a1' if d.getVar('HDS_VUPLUS_BLE') == '1' else ''}"
do_install:append() {
    if [ "${HDS_VUPLUS_BLE}" = "1" ]; then
        install -d ${D}${sysconfdir}/modules-load.d
        printf 'btusb\nbtbcm\nbtintel\nhidp\nuhid\n' > ${D}${sysconfdir}/modules-load.d/hds-vuplus-ble.conf
    fi
}
FILES:${PN} += "${sysconfdir}/modules-load.d/hds-vuplus-ble.conf"
