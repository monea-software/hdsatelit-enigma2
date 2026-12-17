# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# FIN1412A (17.12.2026): depozitul github.com/jmaggard10/nss-llmnr nu mai exista („Repository not found”), iar reteta
# OE-Alliance (meta-oe/recipes-connectivity/libnss-llmnr, adusa de packagegroup-base) are SRCREV = ${AUTOREV}: parsarea
# cadea la git ls-remote (unr1612c-viper4kv30, 02:42). Fixat pe ultimul commit din copia locala (DL_DIR git2), acelasi pe
# care il lua AUTOREV pana acum; sursa vine din copia locala, fara retea.
SRCREV = "347250714c2b9787fdc0fcfb5584d32f70f70cf6"
