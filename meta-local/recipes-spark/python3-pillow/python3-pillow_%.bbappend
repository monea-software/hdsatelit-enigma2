# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (spark), marimea radacinii JFFS2 (paza de 104 MiB): Pillow fara AVIF,
# JPEG 2000 si TIFF (libavif + dav1d, openjpeg, libtiff: ~1,1 MiB comprimat). Imaginea foloseste Pillow pentru PNG/JPEG
# (sigle, afise, coduri QR) si WebP (afise de pe internet), care raman; AVIF/JP2/TIFF nu apar in codul imaginii, iar AV1 nici
# nu s-ar decoda pe SH4 la 450 MHz. Restul optiunilor ca in meta-oe-alliance (python3-pillow_%.bbappend).
DEPENDS:remove:spark = "libavif openjpeg tiff"
PEP517_BUILD_OPTS:spark = " \
    -C platform-guessing=disable \
    -C zlib=enable \
    -C jpeg=enable \
    -C tiff=disable \
    -C freetype=enable \
    -C lcms=enable \
    -C jpeg2000=disable \
    -C webp=enable \
    -C webpmux=enable \
    -C avif=disable \
    -C imagequant=disable \
"
