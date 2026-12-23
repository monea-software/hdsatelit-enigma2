SUMMARY = "HDSatelit: jurnalul sistemului pastrat dupa o oprire necurata, placa Wi-Fi mai tacuta in jurnal"
DESCRIPTION = "Imaginea 0.5.0 (lotul imagine-050). Scriptul de pornire hds-jurnal (rcS S38, rc0 si \
rc6 S39) copiaza la pornire jurnalul de dinainte (messages.0 si messages) in /home/root/logs/messages.cadere numai cand \
ultima oprire n-a fost curata (pana de curent, repornire dura, cadere a nucleului) si scrie semnul opririi curate la \
oprire. Randul din /etc/modprobe.d coboara jurnalul driverului Wi-Fi rtl8188fu la erori (log_level 2) imediat dupa \
incarcarea lui. Rotirea mai mare a jurnalului (1024 KB x 4) e in busybox_%.bbappend. Monea Software pentru HD Satelit."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.0"
# r1: hds-jurnal porneste urmarirea pornirii pe pornirile in dubiu (tools/hds-rezerva.sh din enigma2)
# r2: hds-jurnal porneste la fiecare pornire, in fundal, pasii pornirii si raportul pornirii ratate (tools/hds-raport.sh
#     din enigma2), cand scriptul exista
# r3: pornirea cu media in fundal nu sincronizeaza toate discurile.
# r4 (0.7.6, asistenta 430032): dupa o oprire necurata, un rand "pornire dupa oprire brusca" in hds-caderi.log, cu
#     ultimul rand din messages, ultimul rand al interfetei, ultima comanda opkg/Console si ultima lucrare din Extensii
#     (proba: teste/test_rfu_oprire_brusca_075.py)
# r5 (0.7.8, GBT, asistenta 751207): tot dupa o oprire necurata, ora ultimului semn de viata in /var/run/hds-oprire-brusca;
#     HdsCeas scrie la prima ora sigura cat a stat receptorul fara nucleu pornit (proba: teste/test_gbt_semn_oprire_078.py)
# r8: adresele web vechi sunt instalate si pe receptoarele actualizate.
# r9 (BTS1212I): senzorii si ultimul serviciu pastrati in mostra de dinaintea resetului.
# r10 (BTS1212N, AS546): randul "pornire dupa oprire brusca" si fara jurnalul sistemului (messages gol), daca interfata
#     a scris inainte (proba: teste/test_rjf1212a_pornire_jurnal.py test_fara_messages_tot_se_noteaza)
#     r10: NEU1212A, unirea 0.8.1 a celor doua r9 (BTS1212I si BTS1212N), ca pachetul sa urce pe receptoarele cu r9.
# r11: FLH2112A, the text of the kept sample says how old it can be (the watchdog writes it every 15 minutes, not 60 s)
# r12 had /etc/modprobe.d/hds-r8188eu.conf, which enigma2-hdsatelit already writes with the same option and one more (build/root.mk of the
# image): two packages with one file, so opkg stopped do_rootfs (canary, 22.12.2026). r13: without it; the option stays in the image.
PR = "r13"

SRC_URI = "file://hds-jurnal file://hds-wifi-jurnal file://hds-rtl8188fu.conf"
S = "${UNPACKDIR}"

inherit allarch update-rc.d

do_configure[noexec] = "1"
do_compile[noexec] = "1"

INITSCRIPT_NAME = "hds-jurnal"
# rcS S38: dupa S03mountall si S05checkroot (radacina in scriere), inainte de syslogd (rc5 S20syslog), deci inainte ca
# jurnalul sa se schimbe. rc0/rc6 S39: rc cheama scripturile S din 0 si 6 cu "stop"; dupa K20syslog (syslogd oprit) si
# S20sendsigs, inainte de S40umountfs.
INITSCRIPT_PARAMS = "start 38 S . start 39 0 6 ."

do_install() {
    install -d ${D}${sysconfdir}/init.d ${D}${sbindir} ${D}${sysconfdir}/modprobe.d
    install -m 0755 ${S}/hds-jurnal ${D}${sysconfdir}/init.d/hds-jurnal
    install -m 0755 ${S}/hds-wifi-jurnal ${D}${sbindir}/hds-wifi-jurnal
    install -m 0644 ${S}/hds-rtl8188fu.conf ${D}${sysconfdir}/modprobe.d/hds-rtl8188fu.conf
    # Pluginul reparatiei apartine imaginii si in modul sigur: lista opkg a
    # jurnalului este deja in lista pachetelor originale ale imaginii.
    install -d ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi
    : > ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi/.hds-imagine
    # paze: fara CRLF, sintaxa sh buna, randul install exact (un rand gresit in modprobe.d ar opri placa Wi-Fi)
    for f in ${D}${sysconfdir}/init.d/hds-jurnal ${D}${sbindir}/hds-wifi-jurnal ${D}${sysconfdir}/modprobe.d/hds-rtl8188fu.conf; do
        if grep -q "$(printf '\r')" "$f"; then
            bbfatal "hdsatelit-jurnal: $(basename $f) are sfarsit de rand CRLF"
        fi
    done
    sh -n ${D}${sysconfdir}/init.d/hds-jurnal || bbfatal "hdsatelit-jurnal: hds-jurnal nu e sh valid"
    sh -n ${D}${sbindir}/hds-wifi-jurnal || bbfatal "hdsatelit-jurnal: hds-wifi-jurnal nu e sh valid"
    [ "$(grep -v '^#' ${D}${sysconfdir}/modprobe.d/hds-rtl8188fu.conf | grep -c .)" = 1 ] || \
        bbfatal "hdsatelit-jurnal: hds-rtl8188fu.conf are alte randuri decat randul install"
    grep -qx 'install rtl8188fu /sbin/modprobe --ignore-install rtl8188fu $CMDLINE_OPTS && /usr/sbin/hds-wifi-jurnal' \
        ${D}${sysconfdir}/modprobe.d/hds-rtl8188fu.conf || bbfatal "hdsatelit-jurnal: randul install schimbat"
    grep -q '^F=/proc/net/rtl8188fu/log_level$' ${D}${sbindir}/hds-wifi-jurnal || \
        bbfatal "hdsatelit-jurnal: hds-wifi-jurnal nu scrie in /proc/net/rtl8188fu/log_level"
    grep -q '^SEMN=$D/.oprire-curata$' ${D}${sysconfdir}/init.d/hds-jurnal || \
        bbfatal "hdsatelit-jurnal: hds-jurnal fara semnul opririi curate"
    grep -q 'hds-raport.sh}" urmareste < /dev/null > /dev/null 2>&1 &$' ${D}${sysconfdir}/init.d/hds-jurnal || \
        bbfatal "hdsatelit-jurnal: hds-jurnal nu porneste in fundal raportul pornirii (hds-raport.sh urmareste)"
    grep -q '[[:space:]]rand_oprire_brusca 2> /dev/null$' ${D}${sysconfdir}/init.d/hds-jurnal || \
        bbfatal "hdsatelit-jurnal: hds-jurnal nu scrie randul opririi bruste in hds-caderi.log"
}

FILES:${PN} = "${sysconfdir}/init.d/hds-jurnal ${sbindir}/hds-wifi-jurnal ${sysconfdir}/modprobe.d/hds-rtl8188fu.conf"
FILES:${PN} += "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi/.hds-imagine"
# /sbin/modprobe din kmod (--ignore-install si $CMDLINE_OPTS); kmod e oricum in imagine (0.4.0: kmod 34.2)
RDEPENDS:${PN} = "kmod enigma2-plugin-systemplugins-hdsrutevechi"
