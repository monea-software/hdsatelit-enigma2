# JLF1312A (13.12.2026): MiniDLNA porneste numai cand omul il alege (hds-servere-media, cu configurarea si dosarele lui);
# pachetul nu se mai inscrie singur la pornirea receptorului si nu porneste la instalare cu /etc/minidlna.conf al lui.
INHIBIT_UPDATERCD_BBCLASS = "1"
PR:append = ".hds1"
# hds-servere-media vine cu el (pornirea din Servere media si din web)
RDEPENDS:${PN}:append = " hds-servere-media"
