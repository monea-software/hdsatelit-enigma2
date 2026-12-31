# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (spark), marimea radacinii JFFS2 (paza de 104 MiB): din biblioteca
# standard ies pe spark numai partile care nu pot fi folosite pe un receptor: pydoc_data (textele lui help() din consola
# interactiva, ~0,23 MiB), turtle si turtledemo (grafica Tk, iar Tk nu exista in imagine). python3-misc (cerut de enigma2) le
# aducea; codul imaginii nu le importa. Restul bibliotecii ramane.
do_install:append:spark() {
	rm -rf ${D}${libdir}/python${PYTHON_MAJMIN}/pydoc_data ${D}${libdir}/python${PYTHON_MAJMIN}/turtledemo
	rm -f ${D}${libdir}/python${PYTHON_MAJMIN}/turtle.py ${D}${libdir}/python${PYTHON_MAJMIN}/turtle.pyc
}
