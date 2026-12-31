# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ppp (pppd) pentru receptor, fara OpenSSL: L2TP/IPsec (xl2tpd), PPTP si SSTP pornesc pppd, pornit numai de
# Components/HdsVpn.py.
# - Cu OpenSSL, pppd 2.5.x incarca la pornire furnizorul "legacy" al OpenSSL (MD4 si DES pentru MS-CHAP); imaginea are
#   OpenSSL 4 fara furnizorul legacy (/usr/lib/ossl-modules gol), deci pppd iesea imediat cu "Could not load legacy
#   provider" si L2TP, PPTP, SSTP nu se puteau conecta (proba pe .122 cu VPN Gate).
# - Fara OpenSSL, pppd foloseste MD4, MD5, SHA1 si DES proprii (pppd/ppp-md4.c, ppp-des.c ...): MS-CHAPv2 si MPPE
#   raman. EAP-TLS si PEAP pentru PPP cer OpenSSL, deci se scot (configure o cere); furnizorii VPN folosesc MS-CHAPv2.
# - /etc/ppp/options cu "nostrict-script-checks": pppd 2.5 porneste din fabrica scripturile ip-up/ip-down printr-un
#   descriptor O_PATH (/dev/fd/N); pe receptor execve cade (scriptul iese cu 99, vazut pe .122 cu "debug"), deci
#   scriptul lui HdsVpn (rutarea, DNS-ul, sus.json) nu rula si VPN-ul era repornit in bucla. Cu optiunea, scriptul se
#   porneste dupa cale, ca la pppd 2.4 (fisierele sunt ale lui root, 0700).
# - PR schimbat, ca pachetul sa treaca peste ppp 2.5.4-r0 (cel cu OpenSSL).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://options"
PACKAGECONFIG:remove = "openssl"
EXTRA_OECONF += "--disable-eaptls --disable-peap"
PR:append = ".hds2"

do_install:append () {
	install -m 0644 ${UNPACKDIR}/options ${D}${sysconfdir}/ppp/options
}
