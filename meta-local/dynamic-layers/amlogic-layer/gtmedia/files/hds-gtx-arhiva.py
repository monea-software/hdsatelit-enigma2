# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""GTX Combo (VAL2712A, 29.12.2026): the installer for the internal memory packed again with LZMA.   hds-gtx-arhiva.py <installer.zip> <disk image>

The installer is a zip of the whole system that stays on the boot partition of the USB image, 412 MiB of which 144 must be left for the copies of the receiver. With
deflate the image of HD Satelit does not fit; LZMA sees what repeats between files and takes a third less (measured on the same system: 294 -> 198 MB). The reader of
the box is told in 0001-accept-an-installer-packed-with-LZMA.patch. The old archive is replaced only after the new one was read back and gives the same image."""
import os
import sys
import zipfile
from hashlib import sha256


def suma(stream):
	h = sha256()
	for block in iter(lambda: stream.read(1 << 20), b''):
		h.update(block)
	return h.hexdigest()


def main(arhiva, disc):
	nou, vechi = arhiva + '.nou', os.path.getsize(arhiva)
	with zipfile.ZipFile(arhiva) as z:
		nume = z.namelist()
		if nume != [os.path.basename(disc)]:
			raise SystemExit('the installer must hold only %s, it holds %s' % (os.path.basename(disc), nume))
	with zipfile.ZipFile(nou, 'w', zipfile.ZIP_LZMA) as z:
		z.write(disc, nume[0])
	with open(disc, 'rb') as brut, zipfile.ZipFile(nou) as z, z.open(nume[0]) as inapoi:
		if suma(brut) != suma(inapoi):
			raise SystemExit('the new archive does not give the same image')
	os.replace(nou, arhiva)
	print('the installer: %.1f MiB with deflate, %.1f MiB with LZMA, the same image inside' % (vechi / 1048576, os.path.getsize(arhiva) / 1048576))


if __name__ == '__main__':
	main(*sys.argv[1:])
