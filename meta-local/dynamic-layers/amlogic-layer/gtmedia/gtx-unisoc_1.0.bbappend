# SPDX-License-Identifier: GPL-2.0-only
PR:append:xcyber = ".xcy7"
RDEPENDS:${PN}:append:xcyber = " hds-xcyber-radio"
do_install:append:xcyber() {
    sed -i '1a if [ "$1" = start ] \&\& /etc/init.d/xc-wireless rtl; then exit 0; fi' ${D}${sysconfdir}/init.d/gtx-wireless
}
