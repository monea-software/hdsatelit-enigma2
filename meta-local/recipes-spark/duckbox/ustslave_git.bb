# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2 (masina spark): Incarca firmware-ul coprocesoarelor ST231 (audio.elf, video.elf); il cheama /bin/devinit inainte de init.
# Proba cu sh4-musl in afara OE: se compileaza (fa-duckbox-apps-sh4.sh). Neconstruit inca in OE.
SUMMARY = "Incarca firmware-ul coprocesoarelor ST231 (audio.elf, video.elf); il cheama /bin/devinit inainte de init"
DUCKBOX_UNEALTA = "ustslave"
require duckbox-apps.inc
PR = "r0"
