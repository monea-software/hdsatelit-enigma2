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
RRECOMMENDS:${PN}:append:dm900 = " kernel-module-uinput"
RRECOMMENDS:${PN}:append:dm920 = " kernel-module-uinput"
