# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# NUMAI pentru stratul OE-Alliance 6.0 (pregateste-strat-60.sh il pune peste meta-local/recipes-local/avahi): in 6.0
# reteta din openembedded-core e avahi 0.9~rc5 (eticheta v0.9-rc5, 71b640e6), care contine deja cele trei comiteri
# din amonte puse pe 0.8 de bbappend-ul lui 5.6 (CVE-2025-68471 9c6eb53b, CVE-2026-24401 78eab311, CVE-2025-68468
# f66be13d: toate stramosi ai lui v0.9-rc5, verificat cu git merge-base pe clona din DL_DIR). Peticele nu se mai pun
# (al treilea nu se mai aplica, iar primele doua ar fi intrat a doua oara); raman setarile de securitate ale lui
# avahi-daemon.conf, cu aceleasi opriri. PR:append ca la 5.6.
PR:append = ".hds2"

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
