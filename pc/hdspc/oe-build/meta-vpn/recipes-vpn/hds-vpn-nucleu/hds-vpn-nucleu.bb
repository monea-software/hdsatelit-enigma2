# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-vpn-nucleu: five empty machine packages with the kernel dependencies of each VPN type.
#   hds-vpn-nucleu-tun    (OpenVPN, OpenConnect, strongSwan cu kernel-libipsec, tun2socks)
#   hds-vpn-nucleu-ppp    (L2TP, PPTP, SSTP: pppd)
#   hds-vpn-nucleu-ipsec  (IKEv2 si L2TP/IPsec cu XFRM din nucleu)
#   hds-vpn-nucleu-wireguard (WireGuard and its UDP tunnel dependencies)
#   hds-vpn-nucleu-firewall  (iptables kernel support for VPN routing)
# Dependintele se scriu la impachetare din .config-ul nucleului ACESTEI masini: numai optiunile =m (cele =y sunt deja
# in nucleu), plus modulele facute de hds-vpn-module-ipsec (hds-kernel-module-*: cele IPsec care lipsesc pe
# V20/V30/Protek/V40 si Vu+ Duo 4K, iar pe nucleele expuse V20/V30/Protek/V40 TOATE, refacute cu -mlong-calls, vezi
# hds-vpn-nucleu.inc). Numele au versiunea nucleului in ele (kernel-module-esp4-4.4.35), deci nu se pot instala pe
# alt nucleu.
# Ecranul VPN (Components/HdsVpn.py, pachete()) cere un singur nume pe protocol, ex. "strongswan hds-vpn-nucleu-ipsec".
SUMMARY = "Modulele de nucleu ale VPN-urilor pentru acest receptor"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PV = "1.0"
PR = "r5"

require hds-vpn-nucleu.inc

PACKAGE_ARCH = "${MACHINE_ARCH}"
INHIBIT_DEFAULT_DEPS = "1"
DEPENDS = "virtual/kernel"
do_configure[depends] += "virtual/kernel:do_shared_workdir"

PACKAGES = "${PN}-tun ${PN}-ppp ${PN}-ipsec ${PN}-wireguard ${PN}-firewall"
ALLOW_EMPTY:${PN}-tun = "1"
ALLOW_EMPTY:${PN}-ppp = "1"
ALLOW_EMPTY:${PN}-ipsec = "1"
ALLOW_EMPTY:${PN}-wireguard = "1"
ALLOW_EMPTY:${PN}-firewall = "1"
# dependintele sunt pachetele nucleului (kernel-module-*-<ver>) si ale lui hds-vpn-module-ipsec, alese la impachetare
# din .config: QA-ul build-deps nu le vede ca dependinte de constructie, desi nucleul e in DEPENDS
INSANE_SKIP:${PN}-tun += "build-deps"
INSANE_SKIP:${PN}-ppp += "build-deps"
INSANE_SKIP:${PN}-ipsec += "build-deps"
INSANE_SKIP:${PN}-wireguard += "build-deps"
INSANE_SKIP:${PN}-firewall += "build-deps"

do_compile[noexec] = "1"
do_install () {
    :
}

python populate_packages:prepend () {
    cfg = hds_vpn_config(d)
    kver = hds_vpn_kver(d)
    pn = d.getVar('PN')
    expus, lista = hds_vpn_din_sursa(d, cfg)
    # modulele facute de hds-vpn-module-ipsec (numele lor cu _ in loc de -, ca in listele HDS_VPN_*)
    facute = set(m.replace('-', '_') for (_o, m, _f, _n) in lista)
    # paza: un modul al nucleului intra numai daca nucleul chiar l-a impachetat (pkgdata-ul lui, adus de DEPENDS);
    # .config spune =m si pentru optiuni al caror obiect il face alta optiune (pe 4.4 CRYPTO_NULL=m, dar crypto_null.o
    # vine din CRYPTO_NULL2=y)
    import os
    rr = os.path.join(d.getVar('PKGDATA_DIR'), 'runtime-reverse')
    paza = os.path.exists(os.path.join(rr, 'kernel-%s' % kver))
    if not paza:
        bb.warn('hds-vpn-nucleu: pkgdata-ul nucleului (%s/kernel-%s) lipseste, raman numai la .config' % (rr, kver))
    for fel, var in (('tun', 'HDS_VPN_TUN'), ('ppp', 'HDS_VPN_PPP'), ('ipsec', 'HDS_VPN_IPSEC'),
                     ('firewall', 'HDS_VPN_FIREWALL')):
        dep = []
        for x in d.getVar(var).split():
            o, m = x.split(':')
            if m in facute:
                # al nostru: cel care lipsea din nucleu sau, pe nucleul expus, refacut cu -mlong-calls
                dep.append(hds_vpn_pachet(m, kver, True))
            elif hds_vpn_optiune(cfg, o) == 'm':
                p = hds_vpn_pachet(m, kver)
                if paza and not os.path.exists(os.path.join(rr, p)):
                    bb.note('%s-%s: %s=m, dar nucleul nu are pachetul %s (sarit)' % (pn, fel, o, p))
                    continue
                dep.append(p)
        bb.note('%s-%s (nucleul %s): %s' % (pn, fel, 'expus' if expus else 'sigur', ' '.join(dep) or '(nimic: totul e in nucleu)'))
        d.setVar('RDEPENDS:%s-%s' % (pn, fel), ' '.join(dep))
    # Explicit dependencies also work with opkg --no-install-recommends.
    d.setVar('RDEPENDS:%s-wireguard' % pn, ' '.join(hds_vpn_wireguard(cfg, kver)))
}
