# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PUB2112A (22.12.2026): the Chromium browser is no longer in the list installed by itself on the stick (HDS_COMPLETARI_AUTOMATE_STICK).
# Its present recipe was never built, no feed has it, and one missing name stopped the whole list (CAN2112C, H8.2H Plus). Its card in
# the applications comes back by itself when the package is published. The Google module is not a package: its licence is accepted
# separately, on the receiver.

# Pull the machine-specific card list on initial install and online upgrades.
# Older feeds may lack it. The CDM remains a separate, user-approved download.
RRECOMMENDS:${PN}:append:arm = " hdsatelit-streaming-dovedit"
