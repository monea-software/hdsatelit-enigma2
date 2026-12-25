# HDSatelit: waking from full standby (timer recordings) on Hitube 4K / Hitube 4K Combo too (machine u55, Hi3798MV200;
# HTB1912A 19.12.2026): the same change as dinobot-hihalt-u57.bbappend (the full reason is there: hihalt calls
# "python /usr/bin/timerTask.py", the image has only python3, and the maker's timerTask.py would fail; we replace it with
# files/hds-timerTask.py, our own code).
#
# Archive u55-hihalt-20200828 (sha256 fdbea240, read by HTB1912A on 19.12.2026: hihalt, hipmoc, timerTask.py): hihalt
# still calls "python /usr/bin/timerTask.py"; the common recipe dinobot-hihalt.inc installs the same timerTask.py3 and
# suspend.sh of the layer, so the package has the same 4 files (hihalt, hipmoc, timerTask.py, init.d/suspend) and the
# guards pass the same way. hipmoc is the maker's u55 program: waking on a timer is to be tested on a tester's receiver.
# The body of do_install:append is the same as in dinobot-hihalt-u53.bbappend.
# PR with ".hds1", so the changed package shows in the manifest and in "opkg list-installed".

PR:append = ".hds1"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://hds-timerTask.py"

RDEPENDS:${PN} += "python3-compat2 python3-core python3-misc python3-xml"

do_install:append() {
    f=${D}${bindir}/timerTask.py
    [ -f $f ] || bbfatal "HDSatelit: the recipe ${PN} no longer installs ${bindir}/timerTask.py, review the bbappend"
    grep -a -q 'python /usr/bin/timerTask.py' ${D}${bindir}/hihalt || \
        bbfatal "HDSatelit: hihalt of ${PN} no longer calls 'python /usr/bin/timerTask.py', review the bbappend"
    install -m 0755 ${S}/hds-timerTask.py $f
    if grep -q "$(printf '\r')" $f; then
        bbfatal "HDSatelit: timerTask.py has CRLF, it would not start on the receiver"
    fi
    grep -q '^# HDSatelit timerTask.py: trezirea din oprirea completa' $f || \
        bbfatal "HDSatelit: the installed timerTask.py is not our script"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' $f || \
        bbfatal "HDSatelit: timerTask.py has a Python syntax error"
    # Guard: the package must hold exactly hihalt, hipmoc, timerTask.py and init.d/suspend.
    rest=$(find ${D} ! -type d ! -path ${D}${bindir}/hihalt ! -path ${D}${bindir}/hipmoc \
        ! -path ${D}${bindir}/timerTask.py ! -path ${D}${sysconfdir}/init.d/suspend)
    if [ -n "$rest" ]; then
        bbfatal "HDSatelit: something else appeared in the package ${PN}: $rest"
    fi
    if [ "$(find ${D} ! -type d | wc -l)" != "4" ]; then
        bbfatal "HDSatelit: the package ${PN} does not have exactly 4 files"
    fi
}
