# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# SIM2512A (25.12.2026): on the DM900 and DM920 the bridge of the TBS 5580 asks for the open Si2183 driver by its name there, si2183_tbs (the reason is in
# tbs-frontend-si2183_git.bbappend). The same name is used for request_module and for the I2C device, one line of tbs5580.c.
hds_tbs5580_nume_si2183() {
	sed -i 's/strscpy(info.type, "si2183", I2C_NAME_SIZE);/strscpy(info.type, "si2183_tbs", I2C_NAME_SIZE);/' ${B}/tbs5580.c
	if [ "$(grep -c '"si2183_tbs"' ${B}/tbs5580.c)" != 1 ] || grep -q '"si2183"' ${B}/tbs5580.c; then
		bbfatal "HDSatelit: tbs5580.c asks for si2183 in another way than before"
	fi
}
do_configure:append:dm900() {
	hds_tbs5580_nume_si2183
}
do_configure:append:dm920() {
	hds_tbs5580_nume_si2183
}
PR:append:dm900 = ".hdstbs1"
PR:append:dm920 = ".hdstbs1"
