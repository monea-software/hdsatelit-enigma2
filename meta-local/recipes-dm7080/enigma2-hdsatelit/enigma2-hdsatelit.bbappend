# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Sursa ABI: lcd.ko Dreambox, BSP OE-Alliance meta-dream pentru DM7080.
# Poarta impiedica folosirea accidentala a unei surse de imagine fara OLED-ul nativ.
do_configure:append:dm7080() {
    grep -q '^#define HAVE_HDS_DM7080_OLED 1' ${B}/enigma2_config.h || bbfatal "DM7080: lipseste suportul OLED nativ"
}
