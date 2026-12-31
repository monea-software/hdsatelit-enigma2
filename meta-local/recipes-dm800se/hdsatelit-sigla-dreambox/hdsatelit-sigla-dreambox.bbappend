# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM800SE V1 varianta B (DSE0512A, 05.12.2026): aceeasi poza de pornire ca DM500HD varianta B (reteta din recipes-dm500hd,
# files/pornire-nand.jpg: „porneste din memoria interna”, ce face omul din modul de salvare), cu elf-ul Dream 1.3 al placii.
# Suma arhivei dreambox-bootlogo_1.3_dm800se e aceeasi ca in hdsatelit-pornire-stick.bb (V21B, source.mynonpublic.com).
COMPATIBLE_MACHINE = "^(dm500hd|dm800se)$"
SRC_URI[dm800se.sha256sum] = "8a283442c231e82ee1a2093e53dc5bf52c478e12d22c79af7e7026b52711fc9c"
