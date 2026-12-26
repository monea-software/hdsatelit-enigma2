# HDSatelit: trezirea din oprirea completa (inregistrari programate) si pe Vivant DINOBOT 4K mini (masina u53,
# Hi3798CV200): aceeasi schimbare ca dinobot-hihalt-u57.bbappend (acolo e explicatia intreaga: hihalt cheama
# "python /usr/bin/timerTask.py", imaginea are numai python3, iar timerTask.py al producatorului ar cadea; il inlocuim cu
# files/hds-timerTask.py, cod propriu).
#
# Arhiva u53-hihalt-20200710 (sha256 3d7d72ba, citita de CVD1312A pe 13.12.2026): hihalt cheama tot
# "python /usr/bin/timerTask.py"; reteta comuna dinobot-hihalt.inc pune acelasi timerTask.py3 si suspend.sh din strat,
# deci pachetul are aceleasi 4 fisiere (hihalt, hipmoc, timerTask.py, init.d/suspend) si pazele trec la fel. hipmoc e
# programul u53 al producatorului: trezirea la un temporizator e de probat pe receptorul testerului. Corpul lui
# do_install:append e acelasi cu cel din dinobot-hihalt-u571.bbappend.
# PR cu ".hds1", ca pachetul schimbat sa se vada in manifest si in "opkg list-installed".

PR:append = ".hds1"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://hds-timerTask.py"

RDEPENDS:${PN} += "python3-compat2 python3-core python3-misc python3-xml"

do_install:append() {
    f=${D}${bindir}/timerTask.py
    [ -f $f ] || bbfatal "HDSatelit: reteta ${PN} nu mai instaleaza ${bindir}/timerTask.py, de revazut bbappend-ul"
    grep -a -q 'python /usr/bin/timerTask.py' ${D}${bindir}/hihalt || \
        bbfatal "HDSatelit: hihalt din ${PN} nu mai cheama 'python /usr/bin/timerTask.py', de revazut bbappend-ul"
    install -m 0755 ${S}/hds-timerTask.py $f
    if grep -q "$(printf '\r')" $f; then
        bbfatal "HDSatelit: timerTask.py are CRLF, nu ar porni pe receptor"
    fi
    grep -q '^# HDSatelit timerTask.py: trezirea din oprirea completa' $f || \
        bbfatal "HDSatelit: timerTask.py instalat nu e scriptul nostru"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' $f || \
        bbfatal "HDSatelit: timerTask.py are eroare de sintaxa Python"
    # Paza: in pachet trebuie sa fie exact hihalt, hipmoc, timerTask.py si init.d/suspend.
    rest=$(find ${D} ! -type d ! -path ${D}${bindir}/hihalt ! -path ${D}${bindir}/hipmoc \
        ! -path ${D}${bindir}/timerTask.py ! -path ${D}${sysconfdir}/init.d/suspend)
    if [ -n "$rest" ]; then
        bbfatal "HDSatelit: in pachetul ${PN} a aparut altceva: $rest"
    fi
    if [ "$(find ${D} ! -type d | wc -l)" != "4" ]; then
        bbfatal "HDSatelit: pachetul ${PN} nu are exact 4 fisiere"
    fi
}
