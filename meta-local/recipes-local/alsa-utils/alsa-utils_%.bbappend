# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only

PR:append = ".hds1"

# Pastram metapachetul real si toate utilitarele alese dinamic de OE-Core.
# Cele trei comenzi audio cer cel putin versiunea ALSA a metapachetului.
# Reviziile de impachetare anterioare raman compatibile cu aceste comenzi CLI.
# :append ramane aplicat si dupa populate_packages:prepend din reteta de baza.
FILES:${PN} = ""
ALLOW_EMPTY:${PN} = "1"
RDEPENDS:${PN}:append = " ${PN}-alsactl (>= ${PV}) ${PN}-amixer (>= ${PV}) ${PN}-aplay (>= ${PV})"

# Aceste nume sunt aliasuri RPROVIDES ale pachetului amidi, nu IPK separate.
# amidi ramane dependinta metapachetului si contine toate cele patru comenzi.
RDEPENDS:${PN}:remove = "${PN}-aplaymidi ${PN}-aplaymidi2 ${PN}-arecordmidi ${PN}-arecordmidi2"
