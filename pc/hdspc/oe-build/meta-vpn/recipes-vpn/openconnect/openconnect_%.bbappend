# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# OpenConnect pentru receptor (Cisco AnyConnect, GlobalProtect, Pulse/Juniper, Fortinet, F5, Array prin --protocol),
# pornit de Components/HdsVpn.py cu scriptul lui in locul lui vpnc-script. Mai mic decat reteta din meta-networking:
# - GnuTLS (libgnutls30 e deja in imagine) + lz4; fara libproxy si fara Kerberos/GSSAPI (krb5), fara stoken, PC/SC,
#   PSKC si TPM2: nu sunt pentru un receptor;
# - json-parser din sursa lui (fara pachet in plus);
# - fara vpnc, vpnc-script, bash si python3-core in dependinte: scripturile CSD/HIP (bash) nu le folosim, iar
#   rutarea si DNS-ul le face HdsVpn.py.
PACKAGECONFIG = "gnutls lz4"
DEPENDS:remove = "vpnc krb5"
EXTRA_OECONF += "--without-gssapi --without-stoken --without-libpcsclite --without-libpskc --without-libproxy \
                 --with-builtin-json --without-java --disable-docs --disable-nls"
RDEPENDS:${PN}:remove = "bash python3-core vpnc-script"

# scripturile CSD/HIP/TNCC (bash, python) sunt numai pentru verificarile de "sanatate" ale unor servere de firma,
# pornite doar cu --csd-wrapper; fara ele pachetul nu cere bash
do_install:append () {
    rm -rf ${D}${libexecdir}/openconnect
}
