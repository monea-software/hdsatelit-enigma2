#!/usr/bin/env python3
# verifica-model-usb-h8.py (USB1, 27.11.2026): verifica arhiva _multiboot.zip a imaginii de stick pentru ZGEMMA H8.2H Plus (h8)
# si H8.2H SE (h8se), facuta de classes/hds-usb-image.bbclass. Nu ruleaza nimic din imagine.
# Folosire: python3 -I verifica-model-usb-h8.py <arhiva_multiboot.zip> <h8|h8se>
import io
import sys
import tarfile
import zipfile

if len(sys.argv) != 3 or sys.argv[2] not in ("h8", "h8se"):
	print("folosire: verifica-model-usb-h8.py <arhiva.zip> <h8|h8se>")
	sys.exit(2)
z, m = sys.argv[1], sys.argv[2]
rau = []
with zipfile.ZipFile(z) as a:
	nume = sorted(a.namelist())
	asteptate = sorted(["imageversion", m + "/rootfs.tar.bz2", m + "/uImage", m + "/STARTUP_1", m + "/STARTUP_FLASH"])
	if nume != asteptate:
		rau.append("fisierele arhivei sunt %s, asteptate %s" % (nume, asteptate))
	else:
		u = a.read(m + "/uImage")
		if u[:4] != b"\x27\x05\x19\x56" or len(u) > 12582912:
			rau.append("uImage fara antet sau peste 12 MiB")
		s1 = a.read(m + "/STARTUP_1").decode()
		if "rootsubdir=linuxrootfs1" not in s1 or "rootfstype=ext4" not in s1 or "root=" not in s1:
			rau.append("STARTUP_1 nepotrivit: %r" % s1)
		sf = a.read(m + "/STARTUP_FLASH").decode()
		if "root=ubi0:rootfs" not in sf or "rootfstype=ubifs" not in sf:
			rau.append("STARTUP_FLASH nepotrivit: %r" % sf)
		with a.open(m + "/rootfs.tar.bz2") as f:
			t = tarfile.open(fileobj=io.BytesIO(f.read()), mode="r:bz2")
			membri = {x.name.lstrip("./"): x for x in t.getmembers()}
		for c in ("sbin/init", "sbin/ldconfig", "usr/bin/enigma2", "etc/hdsatelit-model", "etc/fstab", "usr/bin/hds-ocr"):
			if c not in membri:
				rau.append("lipseste %s din rootfs.tar.bz2" % c)
		if "etc/hdsatelit-model" in membri:
			mm = t.extractfile(membri["etc/hdsatelit-model"]).read().decode()
			if "varianta=usb" not in mm or ("machine=%s\n" % m) not in mm:
				rau.append("marcajul modelului nu spune varianta=usb / machine=%s" % m)
		if "etc/fstab" in membri:
			fs = t.extractfile(membri["etc/fstab"]).read().decode()
			if any(r.split()[:3] == ["rootfs", "/", "ubifs"] for r in fs.splitlines() if r.strip()):
				rau.append("fstab spune inca ubifs pentru radacina")
		if "var/lib/opkg/status" in membri:
			st = t.extractfile(membri["var/lib/opkg/status"]).read().decode(errors="replace")
			for bloc in st.split("\n\n"):
				if bloc.startswith("Package: kernel-image") and "Status: install hold installed" not in bloc:
					rau.append("pachetul nucleului nu e tinut pe loc: %s" % bloc.splitlines()[0])
		po = sorted(set(n.split("/")[4] for n in membri if n.startswith("usr/share/enigma2/po/") and n.endswith("/enigma2.mo")))
		print("limbi: %d (%s)" % (len(po), " ".join(po)))
		print("rootfs.tar.bz2: %d intrari" % len(membri))
for r in rau:
	print("RAU " + r)
print("VERIFICARE USB H8: %s" % ("BUNA" if not rau else "RAU (%d)" % len(rau)))
sys.exit(1 if rau else 0)
