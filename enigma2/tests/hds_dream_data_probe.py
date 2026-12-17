# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAT1412A (14.12.2026): partitiile eMMC ale Dreambox One/Two pe o radacina falsa, fara enigma.
Nucleul Dream numeste intrarile din sysfs dupa eticheta (boot, dreambox-data, ...), /proc/partitions pastreaza mmcblk0pN
(sesiunea juandon, comanda 21); nucleul nostru le numeste mmcblk0pN si in sysfs (sesiunea aac33).
Harddisk.dreamDataIdentity se probeaza pe hamul DTP1012A (runda-0013/DAT1412A/test_dat1412a_date_eticheta.py).\nRulare: [HDS_IMAGINE_VECHI=<lib din ca7ef96cc>] python3 tests/hds_dream_data_probe.py (din radacina depozitului)."""
import importlib.util
import os
import re
import shutil
import sys
import tempfile

AICI = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(AICI), "lib", "python", "Tools")


def _incarca(nume, fisier):
	spec = importlib.util.spec_from_file_location(nume, os.path.join(TOOLS, fisier))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	sys.modules[nume] = m
	return m


B = _incarca("hds_block_devices", "BlockDevices.py")
M = _incarca("hds_mediu_imagine_proba", "MediuImagine.py")
M._blocuri = lambda: B

# juandon: /proc/partitions (179:N) si marimile; eticheta fiecaruia (p3 lipseste din /proc/partitions)
JUANDON = [(1, 4096, "bootloader"), (2, 65536, "reserved"), (3, None, "cache"), (4, 8192, "env"), (5, 65536, "recovery"),
	(6, 32768, "boot"), (7, 4194304, "dreambox-rootfs"), (8, 10815488, "dreambox-data")]


def _scrie(cale, text):
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	with open(cale, "w", encoding="ascii", newline="\n") as f:
		f.write(text)


def radacina(dupa_eticheta, partname=True, proc=True, dubla=False):
	r = tempfile.mkdtemp(prefix="dat1412a-")
	cb = os.path.join(r, "sys", "class", "block")
	_scrie(os.path.join(cb, "mmcblk0", "dev"), "179:0\n")
	_scrie(os.path.join(cb, "mmcblk0", "removable"), "0\n")
	linii = ["major minor  #blocks  name", "", " 179        0   15267840 mmcblk0"]
	intrari = list(JUANDON) + ([(9, 1024, "dreambox-data")] if dubla else [])
	for n, blocuri, eticheta in intrari:
		nume = eticheta if dupa_eticheta else "mmcblk0p%d" % n
		if dupa_eticheta and dubla and n == 9:
			nume = "dreambox-data2"
		uevent = "MAJOR=179\nMINOR=%d\nDEVNAME=%s\nDEVTYPE=partition\n" % (n, nume)
		if partname:
			uevent += "PARTNAME=%s\n" % eticheta
		for d in (os.path.join(cb, nume), os.path.join(cb, "mmcblk0", nume)):
			_scrie(os.path.join(d, "dev"), "179:%d\n" % n)
			_scrie(os.path.join(d, "partition"), "%d\n" % n)
			_scrie(os.path.join(d, "uevent"), uevent)
			_scrie(os.path.join(d, "start"), "%d\n" % (n * 100000))
			_scrie(os.path.join(d, "size"), "%d\n" % (2 * (blocuri or 1024)))
		if blocuri is not None:
			linii.append(" 179 %8d %10d mmcblk0p%d" % (n, blocuri, n))
	# zone speciale si alte dispozitive care nu sunt partitii ale discului
	_scrie(os.path.join(cb, "mmcblk0boot0", "dev"), "179:32\n")
	_scrie(os.path.join(cb, "loop0", "dev"), "7:0\n")
	if proc:
		_scrie(os.path.join(r, "proc", "partitions"), "\n".join(linii) + "\n")
	return r


def filtrul_vechi(r):
	"""dreamDataIdentity din ca7ef96cc: numai intrarile mmcblk0pN cu PARTNAME=dreambox-data"""
	cb = os.path.join(r, "sys", "class", "block")
	gasite = []
	for n in sorted(os.listdir(cb)):
		if re.fullmatch(r"mmcblk0p[1-9][0-9]*", n):
			with open(os.path.join(cb, n, "uevent")) as f:
				if "PARTNAME=dreambox-data" in f.read():
					gasite.append(n)
	return gasite



rezultate = []


def proba(nume, conditie):
	rezultate.append((nume, bool(conditie)))
	print("%s %s" % ("BUN " if conditie else "RAU ", nume))


radacini = []
try:
	# 1. sysfs dupa eticheta (nucleul Dream), ca la juandon
	r = radacina(True); radacini.append(r)
	parts = B.diskPartitions("mmcblk0", r)
	harta = dict((p["sysfs"], (p["device"], p["devno"])) for p in parts)
	proba("eticheta: intrarile legate de mmcblk0pN dupa major:minor",
		harta.get("dreambox-data") == ("mmcblk0p8", "179:8") and harta.get("boot") == ("mmcblk0p6", "179:6") and
		harta.get("dreambox-rootfs") == ("mmcblk0p7", "179:7"))
	proba("eticheta: intrarea fara pereche in /proc/partitions (cache, p3) lasata deoparte, fara exceptie", "cache" not in harta)
	proba("eticheta: mmcblk0, mmcblk0boot0 si loop0 nu sunt partitii", not set(harta) & {"mmcblk0", "mmcblk0boot0", "loop0"} and len(parts) == 7)
	proba("eticheta: filtrul vechi nu gasea nimic (cade pe codul vechi)", filtrul_vechi(r) == [])
	r3 = radacina(True, proc=False); radacini.append(r3)
	proba("eticheta fara /proc/partitions: nimic ghicit", B.diskPartitions("mmcblk0", r3) == [])

	# 2. sysfs dupa nume (nucleul nostru, aac33): neschimbat
	r2 = radacina(False); radacini.append(r2)
	parts2 = B.diskPartitions("mmcblk0", r2)
	proba("nume: 8 partitii mmcblk0pN, sysfs = dispozitiv", len(parts2) == 8 and all(p["sysfs"] == p["device"] for p in parts2))
	r4 = radacina(False, proc=False); radacini.append(r4)
	proba("nume fara /proc/partitions: tot 8 (ca inainte)", len(B.diskPartitions("mmcblk0", r4)) == 8)

	# 3. functiile de fisiere date din afara (ca Harddisk): acelasi rezultat
	ext = B.diskPartitions("mmcblk0", None, os.listdir, os.path.exists, lambda p: open(p).read(),
		os.path.join(r, "sys", "class", "block"), os.path.join(r, "sys", "block"), os.path.join(r, "proc", "partitions"))
	proba("functii din afara: acelasi rezultat", ext == parts)

	# 4. MediuImagine.partitiiGptPeDisc: cheile raman mmcblk0pN
	gpt_et = M.partitiiGptPeDisc("mmcblk0", os.path.join(r, "sys", "class", "block"))
	gpt_nu = M.partitiiGptPeDisc("mmcblk0", os.path.join(r2, "sys", "class", "block"))
	proba("partitiiGptPeDisc eticheta: chei mmcblk0pN cu etichetele", gpt_et.get("mmcblk0p8") == "dreambox-data" and
		gpt_et.get("mmcblk0p6") == "boot" and all(re.fullmatch(r"mmcblk0p[0-9]+", k) for k in gpt_et) and len(gpt_et) == 7)
	proba("partitiiGptPeDisc nume: neschimbat (8 partitii)", gpt_nu.get("mmcblk0p8") == "dreambox-data" and len(gpt_nu) == 8)
	r5 = radacina(True, partname=False); radacini.append(r5)
	gpt_fara = M.partitiiGptPeDisc("mmcblk0", os.path.join(r5, "sys", "class", "block"))
	proba("partitiiGptPeDisc eticheta fara PARTNAME: eticheta din numele intrarii", gpt_fara.get("mmcblk0p7") == "dreambox-rootfs")
	# locIntern (copia setarilor pe locul intern): pe Dream tot None, ca pe codul vechi (Dream nu are userdata/kernel/data)
	cmd_j = ("logo=osd0,loaded,0x7f800000 vout=1080p50hz,enable hdmimode=1080p50hz fb_width=1280 fb_height=720 "
		"console=ttyS0,1000000 root=/dev/mmcblk0p7 rootwait rootfstype=ext4 no_console_suspend")
	vechi = os.environ.get("HDS_IMAGINE_VECHI")
	li = [M.locIntern(cmdline=c, sysBlock=os.path.join(x, "sys", "class", "block")) for x in (r, r5) for c in (cmd_j, cmd_j + " moh_image=x")]
	proba("locIntern pe Dream (eticheta): None", li == [None] * 4)
	if vechi:
		spec = importlib.util.spec_from_file_location("mediu_vechi", os.path.join(vechi, "lib", "python", "Tools", "MediuImagine.py"))
		MV = importlib.util.module_from_spec(spec); spec.loader.exec_module(MV)
		proba("locIntern vechi pe aceeasi radacina: tot None", MV.locIntern(cmdline=cmd_j, sysBlock=os.path.join(r, "sys", "class", "block")) is None
			and MV.partitiiGptPeDisc("mmcblk0", os.path.join(r, "sys", "class", "block")) == {})

	# 5. runtimePartitionLayout (diagnosticul din HdsPazaModel)
	cmd = "console=ttyS0,1000000 root=/dev/mmcblk0p7 rootwait"
	lay = B.runtimePartitionLayout(r, {"kernel_part": "mmcblk0p6", "rootfs_part": "mmcblk0p7"}, cmd)
	dev = dict((p["device"], p["label"]) for p in lay.get("partitions", []))
	proba("runtimePartitionLayout eticheta: dispozitive mmcblk0pN, eticheta boot/recovery pastrata",
		dev.get("mmcblk0p6") == "boot" and dev.get("mmcblk0p5") == "recovery" and lay.get("root") == "mmcblk0p7" and len(dev) == 7)
	lay2 = B.runtimePartitionLayout(r2, {"kernel_part": "mmcblk0p6", "rootfs_part": "mmcblk0p7"}, cmd)
	proba("runtimePartitionLayout nume: neschimbat (8 partitii)", len(lay2.get("partitions", [])) == 8)
finally:
	for r in radacini:
		shutil.rmtree(r, ignore_errors=True)

rele = [n for n, b in rezultate if not b]
print("%d/%d bune" % (len(rezultate) - len(rele), len(rezultate)))
sys.exit(1 if rele else 0)
