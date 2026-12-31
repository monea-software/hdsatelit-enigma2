# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# avahi 0.8 (avahi-daemon raspunde pe reteaua locala, pentru numele hdsatelit.local) cu reparatiile din amonte pentru
# trei opriri ale serviciului provocate din retea. avahi 0.9 nu e lansat inca (numai etichete -rc), deci peticele
# celor trei comiteri din ramura master se pun pe 0.8, dupa cele 14 petice ale retetei din openembedded-core:
# - CVE-2025-68471 (assert in lookup_start): 9c6eb53bf2e290aed84b1f207e3ce35c54cc0aa1;
# - CVE-2026-24401 (recursie fara capat in lookup_handle_cname): 78eab31128479f06e30beb8c1cbf99dd921e2524;
# - CVE-2025-68468 (assert gresit in lookup_multicast_callback): f66be13d7f31a3ef806d226bf8b67240179d309a.
# Toate ating numai avahi-core/browse.c; sunt puse in ordinea din amonte. Fisierele din files/ sunt peticele luate de
# la github.com/avahi/avahi/commit/<sha>.patch, cu antetul autorului pastrat si cu Upstream-Status si CVE adaugate.
# bbappend-ul meta-oe-alliance avahi_0.%.bbappend se aplica si el, neschimbat. PR:append schimba versiunea
# pachetelor (aceeasi versiune 0.8, alt continut), ca opkg sa le ia din feed.
PR:append = ".hds2"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += " \
    file://CVE-2025-68471.patch \
    file://CVE-2026-24401.patch \
    file://CVE-2025-68468.patch \
"

# Configurarea stransa: avahi ramane numai pentru numele hdsatelit.local si anunturile din
# reteaua de acasa. Fata de avahi-daemon.conf din pachet:
# - raspunde numai pe interfetele retelei de acasa (cablu si Wi-Fi), deci nu si pe tun0/wg0 ale VPN-ului;
# - nicio alta stiva mDNS pe acelasi port;
# - fara partea wide-area (DNS unicast spre servere din afara; avizele ramase in 0.8 pentru ea nu mai au pe unde intra);
# - limitele de resurse ale procesului (valorile date ca exemplu in fisierul din amonte), ca o greseala in cod sa nu
#   poata lua memoria sau procesele receptorului.
# Restul (publicarea numelui, avahi-publish din hds-nume-local, anunturile serviciilor) ramane neschimbat.
do_install:append() {
    f=${D}${sysconfdir}/avahi/avahi-daemon.conf
    sed -i \
        -e 's/^#\?allow-interfaces=.*/allow-interfaces=eth0,eth1,wlan0,wlan1/' \
        -e 's/^#\?disallow-other-stacks=.*/disallow-other-stacks=yes/' \
        -e 's/^#\?enable-wide-area=.*/enable-wide-area=no/' \
        -e 's/^#\?rlimit-core=.*/rlimit-core=0/' \
        -e 's/^#\?rlimit-data=.*/rlimit-data=8388608/' \
        -e 's/^#\?rlimit-fsize=.*/rlimit-fsize=0/' \
        -e 's/^#\?rlimit-nofile=.*/rlimit-nofile=768/' \
        -e 's/^#\?rlimit-stack=.*/rlimit-stack=8388608/' \
        -e 's/^#\?rlimit-nproc=.*/rlimit-nproc=3/' \
        "$f"
    for r in 'allow-interfaces=eth0,eth1,wlan0,wlan1' 'disallow-other-stacks=yes' 'enable-wide-area=no' \
             'rlimit-core=0' 'rlimit-nofile=768' 'rlimit-nproc=3'; do
        grep -qx "$r" "$f" || bbfatal "avahi-daemon.conf: lipseste randul $r (fisierul din amonte s-a schimbat?)"
    done
}

# AVH0112A (01.12.2026, asistenta AS348, Vu+ Zero 4K 0.8.0): dupa o cadere de curent /run/avahi-daemon/pid ramasese GOL
# (/run statea pe disc la receptoarele actualizate din meniu: RUN1 il face tmpfs numai prin volatile-media). Cu el gol,
# libdaemon citeste pid 0: `avahi-daemon -c` raspunde "ruleaza" (kill(0, 0) reuseste), iar `avahi-daemon -k` trimite
# SIGTERM grupului de procese al celui care cheama scriptul. La repornire K19avahi-daemon omora asa scriptul `rc 6`,
# S90reboot nu mai rula si receptorul ramanea agatat pana la scoaterea din priza; tot de aici avahi nu mai pornea (start
# vedea "ruleaza"). d_curata_pid sterge, inaintea oricarei actiuni (start, stop, restart, reload, status, deci inainte de
# -c, -k si -r), fisierul pid care nu e al unui avahi-daemon viu: gol, stricat, 0 sau 1, mort sau al altui program (pid
# refolosit dupa o repornire). Un pid bun nu se atinge. Ambele locuri (avahi 0.9 scrie in /run, avahi 0.8 in /var/run).
# Aceeasi paza a fost probata pe receptorul utilizatorului (AS348); proba PC: teste/test_jrn_avh_avahi_pid_080.py.
PR:append = ".hdsavh1"

python hds_avahi_pid_viu() {
    import pathlib
    import subprocess
    cale = pathlib.Path(d.getVar('D') + d.getVar('sysconfdir') + '/init.d/avahi-daemon')
    if not cale.is_file():
        return
    text = cale.read_text()
    ancora = 'SCRIPTNAME=/etc/init.d/$NAME\n'
    caz = '\ncase "$1" in\n    start)\n'
    if text.count(ancora) != 1 or text.count(caz) != 1 or text.count('$DAEMON -c && $DAEMON -k') != 1 \
            or 'd_curata_pid' in text:
        bb.fatal('avahi: init-ul s-a schimbat; paza pid-ului trebuie vazuta din nou (AVH0112A)')
    functie = '\n'.join([
        '',
        '# HDSatelit: un pid gol, stricat, mort sau al altui program facea `avahi-daemon -c` sa spuna "ruleaza" si',
        '# `avahi-daemon -k` sa omoare grupul celui care cheama scriptul (rc 6 la repornire). Se sterge inainte de -c, -k si -r.',
        'd_curata_pid() {',
        '    for hds_f in /run/avahi-daemon/pid /var/run/avahi-daemon/pid; do',
        '        [ -e "$hds_f" ] || continue',
        '        hds_p=$(cat "$hds_f" 2>/dev/null)',
        '        case "$hds_p" in',
        "            ''|*[!0-9]*) rm -f \"$hds_f\"; continue ;;",
        '        esac',
        '        if [ "$hds_p" -le 1 ] 2>/dev/null || [ "$(cat "/proc/$hds_p/comm" 2>/dev/null)" != "$NAME" ]; then',
        '            rm -f "$hds_f"',
        '        fi',
        '    done',
        '    return 0',
        '}',
        ''])
    text = text.replace(ancora, ancora + functie, 1)
    text = text.replace(caz, '\nd_curata_pid\n' + caz, 1)
    cale.write_text(text)
    if subprocess.run(['sh', '-n', str(cale)]).returncode != 0:
        bb.fatal('avahi: init-ul nu e sh valid dupa paza pid-ului (AVH0112A)')
}
do_install[postfuncs] += "hds_avahi_pid_viu"
