# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# strongSwan pentru receptor, ca CLIENT VPN (IKEv2 si L2TP/IPsec), pornit numai de Components/HdsVpn.py:
# - charon (fara systemd) + swanctl/vici: configurarea o scrie HdsVpn in /var/run/hds-vpn, nimic nu porneste singur
#   (fara stroke/starter, deci fara /etc/init.d/ipsec);
# - logarea la furnizori: eap-identity, eap-mschapv2 (NordVPN, Surfshark, Proton, IPVanish...), eap-md5, eap-tls,
#   eap-peap, eap-dynamic; xauth-generic si IKEv1 (L2TP/IPsec cu cheie comuna, inca la multi furnizori);
# - md4 si des proprii (MS-CHAPv2 cere MD4 si DES, pe care OpenSSL 4 le are numai in furnizorul legacy);
# - kernel-libipsec: ESP in spatiul utilizatorului, prin tun, pe nucleele fara XFRM_USER/ESP (V20, V30, Protek 4K X2,
#   V40, Vu+ Duo 4K); numai mod tunel (src/libipsec/ipsec_sa.c), deci L2TP/IPsec acolo cere hds-vpn-module-ipsec.
#   Pe celelalte modele HdsVpn foloseste kernel-netlink (XFRM din nucleu) si nu incarca kernel-libipsec.
# - fara sqlite (numai pentru serverele cu baza de date).
PACKAGECONFIG = "charon curl openssl swanctl xauth-generic eap-identity eap-mschapv2 des"
EXTRA_OECONF += "--enable-md4 --enable-eap-md5 --enable-kernel-libipsec --enable-ikev1 --enable-eap-tls --enable-eap-peap \
                 --enable-eap-dynamic"

# un singur pachet de cerut din ecranul VPN (regula 1f: omul nu alege piese): strongswan aduce si piesele clientului
RDEPENDS:${PN} += "${PN}-plugin-openssl ${PN}-plugin-md4 ${PN}-plugin-des ${PN}-plugin-eap-identity \
                   ${PN}-plugin-eap-mschapv2 ${PN}-plugin-eap-md5 ${PN}-plugin-eap-tls ${PN}-plugin-eap-peap \
                   ${PN}-plugin-eap-dynamic ${PN}-plugin-xauth-generic ${PN}-plugin-kernel-libipsec \
                   ${PN}-plugin-curl"
