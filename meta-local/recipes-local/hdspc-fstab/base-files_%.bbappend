# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112B: HD Satelit OS cu sloturi A/B: partitiile se montează după ETICHETA (nu după UUID/nume de dispozitiv scrise de wic), fiindcă
# radacina slotului B vine din alta constructie decat discul pe care e scrisa. Numai pe masina hdspc.
# PCP1312A 16.12: fara „nofail” si cu tipul exact: mount-ul busybox trimite nofail sistemului de fisiere (vfat: „Unknown parameter”), deci /boot
# si /media/hdd nu se montau niciodata, iar automount-ul punea ESP-ul pe /media/hdd. hdspc-primapornire trece apoi etichetele pe PARTUUID.
do_install:append:hdspc() {
	cat >> ${D}${sysconfdir}/fstab <<EOF
LABEL=HDSBOOT	/boot	vfat	noatime	0	0
LABEL=HDS-DATE	/media/hdd	ext4	noatime	0	0
EOF
}
