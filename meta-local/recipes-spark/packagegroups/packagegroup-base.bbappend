# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). meta-oe-alliance pune libnss-llmnr in
# RDEPENDS:packagegroup-base-zeroconf pe toate masinile; e un modul NSS (sursa include <nss.h>), iar musl n-are NSS deloc:
# nu se compileaza si n-ar avea cine sa-l incarce. openembedded-core face la fel cu libnss-mdns: il pune numai pe
# :libc-glibc (packagegroup-base.bb). avahi-daemon ramane. Numai pe spark.
RDEPENDS:packagegroup-base-zeroconf:remove:spark = "libnss-llmnr"
