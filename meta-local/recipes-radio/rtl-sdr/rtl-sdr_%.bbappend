# librtlsdr pentru radioul DAB+ prin USB. Reteta e cea din stratul OE-Alliance (meta-oe/recipes-multimedia/rtl-sdr/rtl-sdr_git.bb, fork old-dab la
# SRCREV 64ff2ac, cu suport pentru E4000, FC0012, FC0013, R820T/R860, R828D si DETACH_KERNEL_DRIVER=ON); nu facem alt furnizor al aceleiasi
# biblioteci. Aici se schimba numai ce e gresit pentru noi:
# - licenta: antetul src/librtlsdr.c spune „either version 2 of the License, or (at your option) any later version”, iar COPYING (md5 751419...)
#   e textul GPLv2; reteta declara GPL-2.0-only. Conteaza: hds-dab-sdr e GPL-3.0-or-later si n-ar putea lega o biblioteca numai-GPLv2.
# - DETACH_KERNEL_DRIVER ramane pornit: driverul dvb_usb_rtl28xxu se desprinde numai de stickul deschis si se reataseaza la inchidere. Fara
#   blacklist: alt stick poate fi chiar tunerul DVB-T al omului.
# - pachetul cu gzip, ca restul feedului. rtl_tcp vine in pachet, dar nu porneste nimic singur.
LICENSE = "GPL-2.0-or-later"
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
