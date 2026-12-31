# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112B: HD Satelit OS cu sloturi A/B: partitiile se montează după ETICHETA (nu după UUID/nume de dispozitiv scrise de wic), fiindcă
# radacina slotului B vine din alta constructie decat discul pe care e scrisa. Numai pe masina hdspc.
do_install:append:hdspc() {
	cat >> ${D}${sysconfdir}/fstab <<EOF
LABEL=HDSBOOT	/boot	auto	noatime,nofail	0	0
LABEL=HDS-DATE	/media/hdd	ext4	noatime,nofail	0	0
EOF
}
