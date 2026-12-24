# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (spark), marimea radacinii JFFS2 (paza de 104 MiB): in imagine sg3-utils
# intra numai pentru biblioteca libsgutils2, de care e legat sdparm (cerut de initscripts pentru discurile USB). Cele ~80 de
# programe sg_* (~0,9 MiB comprimat) nu le foloseste nimic din imagine (nici enigma2, nici scripturile). Pe spark biblioteca
# sta intr-un pachet al ei (libsgutils2), deci sdparm o cere pe ea, iar programele raman in feed (sg3-utils).
PACKAGE_BEFORE_PN:append:spark = " libsgutils2"
# biblioteca se numeste libsgutils2-1.49.so.2 (cu versiunea in nume), deci tiparul are * dupa libsgutils2; libsgutils2.so
# (legatura pentru compilare) ramane in -dev
FILES:libsgutils2 = "${libdir}/libsgutils2*${SOLIBS}"
