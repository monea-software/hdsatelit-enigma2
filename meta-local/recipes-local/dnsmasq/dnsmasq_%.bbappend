# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HSP1512A (15.12.2026): dnsmasq il porneste numai reteaua Wi-Fi a receptorului (Components/HdsReteaWifiReceptor.py),
# legat numai de placa Wi-Fi din modul punct de acces; fara pornire la boot (ar lua portul 53 pe toate placile).
# Numai DHCP si DNS: fara TFTP, ipset, scripturi, DHCPv6 (mai mic in imagine).
INITSCRIPT_PARAMS = "stop 20 0 1 6 ."
PACKAGECONFIG = "dhcp inotify ${@bb.utils.contains('MACHINE_FEATURES', 'rtc', '', 'broken-rtc', d)}"
PR:append = ".hsp1"
