# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HSP1512A (15.12.2026): hostapd il porneste numai reteaua Wi-Fi a receptorului (Components/HdsReteaWifiReceptor.py),
# cu fisierul ei de setari; fara pornire la boot cu /etc/hostapd.conf (ar lua placa Wi-Fi de la wpa_supplicant).
INITSCRIPT_PARAMS = "stop 20 0 1 6 ."
PR:append = ".hsp1"
