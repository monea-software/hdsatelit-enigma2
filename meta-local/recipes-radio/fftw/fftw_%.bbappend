# FFTW pentru hds-dab-sdr: numai pachetul cu gzip, ca restul feedului. Reteta din meta-openembedded construieste varianta float cu NEON (--enable-single
# --enable-neon), cea folosita de program. Antetele FFTW 3.3.11 spun „either version 2 of the License, or (at your option) any later version”; reteta
# scrie GPL-2.0-only, iar pentru legarea cu hds-dab-sdr (GPL-3.0-or-later) conteaza antetele.
LICENSE = "GPL-2.0-or-later"
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
