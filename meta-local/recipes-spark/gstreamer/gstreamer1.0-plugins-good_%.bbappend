# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4 STx7111 la 450 MHz), marimea radacinii JFFS2 (136 MiB fata
# de pragul de 104): decodarea software VP8/VP9 (libvpx) nu are cum merge in timp real pe procesorul placii (filmele merg prin
# decodorul ST, player2/dvbmediasink), iar pluginul si biblioteca lui ocupa loc degeaba. Numai pe spark.
# Runda 2 a marimii: nici gdk-pixbuf (pluginul gdkpixbufdec, singurul care aducea libgdk-pixbuf si, prin ea, shared-mime-info
# cu ~1,1 MiB de XML MIME). Imaginile din enigma2 se decodeaza cu ePicLoad (libjpeg/libpng), nu prin GStreamer; codul imaginii
# nu cere gdkpixbuf nicaieri.
PACKAGECONFIG:remove:spark = "vpx gdk-pixbuf"
