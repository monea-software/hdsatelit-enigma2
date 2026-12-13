# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), numai pe spark (Galaxy Innovations S 8120, radacina JFFS2 de 119 MiB, paza de 104 MiB): bytecode-ul
# Python al bibliotecii standard si al pachetelor python3-* se compileaza fara coloanele din urmele erorilor
# (PYTHONNODEBUGRANGES=1, ca -X no_debug_ranges): in traceback lipsesc numai semnele ^^^^, codul e acelasi. Pe sursele 3.14
# compilatele ies cu ~21% mai mici (masurat: 4,52 -> 3,56 MiB comprimat pe biblioteca standard), ~1,9 MiB pe radacina spark.
# Unde: in do_install-ul retetelor care compileaza pentru tinta (python3 insusi, prin make install, si cele cu
# conf/python/python3-compileall.inc din meta-oe-alliance: python3 -m compileall -o2 -b ${D} -d /). Variabila se exporta
# numai in do_install-ul lor, nu global (altfel s-ar schimba semnaturile tuturor retetelor, si native, si allarch).
# Mostenita din conf/machine/spark.conf (INHERIT), deci numai in constructiile gis8120. Nu se ating retetele native si nici cele
# allarch (pachetele Python pure, comune tuturor masinilor in feed): acelea raman la fel pe toate masinile.
python () {
    if bb.data.inherits_class('native', d) or bb.data.inherits_class('nativesdk', d) or bb.data.inherits_class('cross', d):
        return
    if bb.data.inherits_class('allarch', d) or d.getVar('PACKAGE_ARCH') == 'all':
        return
    if d.getVar('PN') == 'python3' or 'compileall' in (d.getVar('do_install', False) or ''):
        d.prependVar('do_install', '\texport PYTHONNODEBUGRANGES=1\n')
}
