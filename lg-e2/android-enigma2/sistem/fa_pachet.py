# -*- coding: utf-8 -*-
"""E2A2412A: from the root filesystem of a receiver image (din_imagine.py) makes the one that goes into the Android application.
  py -3.12 -I fa_pachet.py ROOTFS.tar OUT.tar[.gz] FOLDER_WITH_OURS [FOLDER_WITH_CHANGES [FOLDER_WITH_LISTS]]
FOLDER_WITH_OURS: files put over it, at their path in the root (lib/libc.so.6, lib/ld-linux-armhf.so.3, usr/lib/hds/radacina.so ...).
FOLDER_WITH_CHANGES: files of the image changed before its next version (petice.py); their compiled ones stay out, the application makes them again at the first start.
FOLDER_WITH_LISTS: the lists of the packages after liste.py; one is taken only where it is the list of this image with rows less.
 - absolute links become relative ones: the kernel of Android would follow them in its own root;
 - hard links become symbolic: Android gives applications no hard links;
 - no owner, no device files, no setuid bits; every folder can be entered and written by the user of the application;
 - left out: what an application can not use (kernel modules and tools, firmware, the servers that need root, the boot files, the web browser that draws on the board's own
   screen);
 - left out: the closed programs of the maker of the board, after the image's own list of licences (inchise.py); the lists no longer name them."""
import io
import os
import posixpath
import re
import sys
import tarfile

FARA = re.compile(r"""^(boot|dev|proc|sys|run|lib/udev|usr/lib/udev|lib/systemd|usr/lib/systemd|lib/modules|lib/firmware|etc/udev|usr/lib/xtables|usr/lib/libv4l
	|usr/share/(apploader\.bin|usb_modeswitch|alsa/ucm2|hds-ocr|tessdata|X11/locale|doc|man|info)
	|usr/lib/(girepository-1\.0|gobject-introspection|pkgconfig|cmake|opkg/alternatives)
	|usr/lib/(libWPEWebKit-2\.0\.so.*|wpe-webkit-2\.0)|usr/libexec/wpe-webkit-2\.0|usr/bin/hds-navigator
	|usr/lib/hds-pornire|tmp/uImage[^/]*|etc/Wireless)(/|$)""", re.X)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from inchise import Inchise, informatii
from meniu import ascunde

intrare, iesire = sys.argv[1:3]
noi, vechi = {}, set()
for nr, dosarul in enumerate(sys.argv[3:5]):
	for d, _, fis in os.walk(dosarul):
		for f in fis:
			c = os.path.join(d, f)
			x = posixpath.normpath(os.path.relpath(c, dosarul).replace("\\", "/"))
			noi[x] = c
			if nr and x.endswith(".py"):
				vechi.add(x + "c")

liste = {}
for d, _, fis in os.walk(sys.argv[5] if len(sys.argv) > 5 else ""):
	for f in fis:
		with open(os.path.join(d, f), "rb") as g:
			liste[posixpath.normpath(os.path.relpath(os.path.join(d, f), sys.argv[5]).replace("\\", "/"))] = g.read()

dosare = set()
n = {"abs": 0, "hard": 0, "fara": 0, "fisiere": 0, "octeti": 0}
mod = "w:gz" if iesire.endswith("gz") else "w"
extra = {"compresslevel": 6} if mod == "w:gz" else {}
with tarfile.open(intrare) as a, tarfile.open(iesire, mod, format=tarfile.GNU_FORMAT, **extra) as b:
	inchise = Inchise(a)
	n["inchise"] = len(inchise.fisiere)
	for m in a.getmembers():
		nume = posixpath.normpath(m.name)
		if nume == "." or nume in inchise.fisiere:
			continue
		if FARA.match(nume) or m.isdev() or nume in noi or nume in vechi or nume.endswith((".a", ".la")):
			n["fara"] += 1
			continue
		m.name, m.uid, m.gid, m.uname, m.gname = nume, 0, 0, "", ""
		m.mode = (m.mode & 0o777) | (0o700 if m.isdir() else 0o600)
		if m.issym() and m.linkname.startswith("/"):
			m.linkname = posixpath.relpath(m.linkname, "/" + posixpath.dirname(nume))
			n["abs"] += 1
		if m.islnk():
			m.type = tarfile.SYMTYPE
			m.linkname = posixpath.relpath("/" + posixpath.normpath(m.linkname), "/" + posixpath.dirname(nume))
			n["hard"] += 1
		if m.isdir():
			dosare.add(nume)
		n["fisiere"] += 1
		n["octeti"] += m.size if m.isreg() else 0
		m.pax_headers = {}
		nou = inchise.schimbate.get(nume)
		if nume == "usr/lib/enigma.info":
			nou = informatii(a.extractfile(m).read(), displaybrand="Android", displaymodel="TV")		# what the person reads in About; "model" stays, the code asks it
		if nume == "usr/share/enigma2/menu.xml":
			nou = ascunde(a.extractfile(m).read())		# without the rows that cannot work here (plugin-proba/ascunse.json)
		if nume in liste and nou is None and set(liste[nume].splitlines()) <= set(a.extractfile(m).read().splitlines()):
			nou = liste[nume]
			n["liste"] = n.get("liste", 0) + 1
		if nou is not None:
			m.size = len(nou)
		b.addfile(m, io.BytesIO(nou) if nou is not None else a.extractfile(m) if m.isreg() else None)
	def dosar(nume):
		if nume and nume not in dosare:
			dosar(posixpath.dirname(nume))
			dosare.add(nume)
			t = tarfile.TarInfo(nume)
			t.type, t.mode = tarfile.DIRTYPE, 0o755
			b.addfile(t)
	for nume, c in sorted(noi.items()):
		dosar(posixpath.dirname(nume))
		t = tarfile.TarInfo(nume)
		d = open(c, "rb").read()
		t.size, t.mode = len(d), 0o755
		b.addfile(t, io.BytesIO(d))
		n["octeti"] += len(d)
	for nume in ("dev/shm", "dev/input", "proc/stb", "run/lock", "sys", "tmp"):
		dosar(nume)
print(n, "file: %.0f MB" % (os.path.getsize(iesire) / 2 ** 20))
