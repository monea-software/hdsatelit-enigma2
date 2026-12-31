# -*- coding: utf-8 -*-
# fa-ipk.py: face un pachet .ipk (ar: debian-binary, control.tar.gz, data.tar.gz) dintr-un dosar cu radacina si campurile
# control date pe linia de comanda, NUMAI pentru probele navigatorului mic pe un receptor (NSF0512A, 05.12.2026): ca
# instalarea si stergerea sa treaca prin opkg (Extensii, catalogul), la fel ca pachetele adevarate din feed. Pachetele
# de publicat le face reteta OE (netsurf-fb_3.11.bb), nu unealta asta.
# Folosire: py -3.12 fa-ipk.py <radacina> <iesire.ipk> Package=... Version=... Architecture=... [Depends=...] [Description=...]
import io
import os
import sys
import tarfile
import time


def tar_gz(intrari):
	b = io.BytesIO()
	with tarfile.open(fileobj=b, mode="w:gz", format=tarfile.GNU_FORMAT) as t:
		for nume, cale, date in intrari:
			if cale is not None:
				t.add(cale, arcname=nume, recursive=False, filter=lambda i: (setattr(i, "uid", 0), setattr(i, "gid", 0),
					setattr(i, "uname", "root"), setattr(i, "gname", "root"), i)[-1])
			else:
				i = tarfile.TarInfo(nume)
				i.size = len(date)
				i.mtime = int(time.time())
				i.mode = 0o644
				t.addfile(i, io.BytesIO(date))
	return b.getvalue()


def membru_ar(nume, date):
	antet = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (nume, int(time.time()), 0, 0, "100644", len(date))
	return antet.encode("ascii") + date + (b"\n" if len(date) % 2 else b"")


def main(a):
	radacina, iesire = a[0], a[1]
	campuri = dict(x.split("=", 1) for x in a[2:])
	control = "".join("%s: %s\n" % (k, campuri[k]) for k in ("Package", "Version", "Architecture", "Maintainer", "Depends",
		"Section", "Description") if campuri.get(k))
	date = [("./", radacina, None)]
	for d, dosare, fisiere in os.walk(radacina):
		dosare.sort()
		for n in sorted(dosare) + sorted(fisiere):
			cale = os.path.join(d, n)
			date.append(("./" + os.path.relpath(cale, radacina).replace(os.sep, "/"), cale, None))
	ctl = tar_gz([("./control", None, control.encode("utf-8"))])
	dat = tar_gz(date)
	with open(iesire, "wb") as f:
		f.write(b"!<arch>\n" + membru_ar("debian-binary", b"2.0\n") + membru_ar("control.tar.gz", ctl) + membru_ar("data.tar.gz", dat))
	print(iesire, os.path.getsize(iesire))


main(sys.argv[1:])
