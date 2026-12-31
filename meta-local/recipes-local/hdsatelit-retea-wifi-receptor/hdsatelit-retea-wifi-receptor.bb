# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Reteaua Wi-Fi a receptorului (HSP1512A, 15.12.2026, pentru 0.8.2): receptorul face singur o retea Wi-Fi (punct de
# acces) pentru telefonul sau tableta omului fara router Wi-Fi: afisajul pe telefon (/display) si interfata web.
# Programele le porneste si le opreste numai Components/HdsReteaWifiReceptor.py din enigma2 (Meniu > Retea & Internet >
# Reteaua Wi-Fi a receptorului), cu fisierele lui din /var/run/hds-retea-wifi; la pornirea receptorului nu porneste
# nimic singur (hostapd_%.bbappend si dnsmasq_%.bbappend scot pornirea lor de la boot).
#   hostapd: punctul de acces WPA2 prin nl80211 (placile si stick-urile al caror driver stie modul AP);
#   dnsmasq: adresele pentru telefon (DHCP) si numele (DNS) catre receptor, ca telefonul sa deschida singur pagina;
#   iw: intrebarea „stie placa modul AP?” (Supported interface modes) inainte sa aratam meniul.
# In imagine, nu din feed: omul fara router de obicei nu are nici internet pe receptor.
SUMMARY = "Reteaua Wi-Fi a receptorului: hostapd, dnsmasq si iw"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.0"
PR = "r0"

inherit packagegroup

RDEPENDS:${PN} = "hostapd dnsmasq iw"
# internetul impartit (optional, implicit Nu): NAT cu iptables, numai pe nucleele cu tabela nat (V20 si Zgemma H8 n-o au)
RRECOMMENDS:${PN} = "iptables iptables-module-xt-nat"
